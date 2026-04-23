import os
import logging
import asyncio
import time
import re
import json
from typing import Optional, Tuple, List, Dict
from openai import OpenAI
import anthropic
import google.generativeai as genai

from config.settings import get_provider_for_model
from services.cost_tracker import (
    track_openai_call, 
    track_anthropic_call,
    track_google_call, 
    start_call_timer
)
from services.generalized_preferences import (
    parse_natural_language_preferences,
    UserPreference,
    MatchStrategy,
    PreferenceAction
)

# Global rate limit tracking
rate_limit_state = {
    "last_request_time": 0,
    "min_interval": 0.1,  # Minimum 100ms between requests
    "requests_remaining": None,
    "tokens_remaining": None,
    "reset_time": None
}

def _get_max_tokens_for_schema(schema_type: str) -> int:
    """Get appropriate token limits based on schema type and subsection count."""
    token_limits = {
        "content": 12000,                  # Individual subsection content generation (increased to prevent truncation of worked examples)
        "structure": 6000,                  # Course structure generation
        "classification": 2000,             # Document classification
        "sanitization": 2000,               # Content sanitization
        "document_analysis_enhanced": 4000, # Document analysis
        "preference_parsing": 3000,         # User preference parsing
    }
    return token_limits.get(schema_type, 4000)  # Default to 4000

def call_openai_llm(model: str, prompt: str, response_format: str = "json_object", system_message: Optional[str] = None, schema_type: str = "content", section_structure: dict = None):
    """Call OpenAI API with structured outputs
    
    Args:
        model: OpenAI model name
        prompt: The prompt to send
        response_format: "json_object" or "text"
        system_message: Optional system message
        schema_type: "content", "structure", "classification", or "sanitization"
    """
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise Exception("OPENAI_API_KEY environment variable not set")
        
        # Use longer timeout for large GPT-4.1/4o calls (structure extraction and content generation both send large prompts)
        timeout = 120.0 if any(x in model for x in ["gpt-4.1", "gpt-4o"]) else 20.0
        client = OpenAI(api_key=api_key, timeout=timeout)
        
        # Determine system message and response format
        if system_message is None:
            if response_format == "text":
                system_message = "You are a helpful teacher that creates educational content. Always respond with clean, well-formatted text without any JSON structure, quotes, or extra formatting."
            else:
                system_message = "You are a helpful teacher that generates structured JSON objects for building comprehensive courses."
        
        if response_format == "text":
            response_format_param = {"type": "text"}
        else:
            # Use structured outputs with JSON schema for better reliability
            # Use explicit schema_type parameter instead of prompt detection
            if schema_type == "sanitization":
                # JSON schema for user instruction sanitization
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "instruction_sanitization",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "is_valid": {
                                    "type": "boolean",
                                    "description": "Whether the input contains legitimate educational preferences"
                                },
                                "educational_preferences": {
                                    "type": "string", 
                                    "description": "Cleaned and normalized educational preferences if valid"
                                },
                                "rejection_reason": {
                                    "type": "string",
                                    "description": "Reason for rejection if not valid"
                                }
                            },
                            "required": ["is_valid", "educational_preferences", "rejection_reason"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "preference_parsing":
                # JSON schema for preference parsing
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "preference_parsing",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "preferences": {
                                    "type": "array",
                                    "description": "Array of parsed user preferences",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "preference_type": {
                                                "type": "string",
                                                "description": "Type of preference (e.g., source, content_type, learning_style, section, difficulty, author, date_range, topic, etc.)"
                                            },
                                            "action": {
                                                "type": "string",
                                                "enum": ["prioritize", "deprioritize", "include", "exclude"],
                                                "description": "What to do with matched content"
                                            },
                                            "target_values": {
                                                "type": "array",
                                                "items": {"type": "string"},
                                                "description": "Values to match against"
                                            },
                                            "weight": {
                                                "type": "number",
                                                "minimum": 0.0,
                                                "maximum": 1.0,
                                                "description": "Importance of this preference"
                                            },
                                            "match_strategy": {
                                                "type": "string",
                                                "enum": ["ai_classification", "semantic"],
                                                "description": "How to match values"
                                            }
                                        },
                                        "required": ["preference_type", "action", "target_values", "weight", "match_strategy"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["preferences"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "preference_element_extraction":
                # JSON schema for extracting elements relevant to novel preference types
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "preference_element_extraction",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "elements": {
                                    "type": "array",
                                    "description": "Elements extracted from document relevant to the preference type",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "title": {
                                                "type": "string",
                                                "description": "Title or name of the element"
                                            },
                                            "confidence": {
                                                "type": "number",
                                                "minimum": 0.0,
                                                "maximum": 1.0,
                                                "description": "Confidence that this element is relevant to the preference type"
                                            },
                                            "description": {
                                                "type": "string",
                                                "description": "Description of the element and why it's relevant"
                                            },
                                            "domain": {
                                                "type": "string",
                                                "description": "Domain or category of this element (e.g., metadata, content, structure)"
                                            },
                                            "value": {
                                                "type": "string",
                                                "description": "The actual value or text of the element"
                                            }
                                        },
                                        "required": ["title", "confidence", "description", "domain", "value"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["elements"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "classification":
                # JSON schema for document classification
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "document_classification",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "document_type": {
                                    "type": "string",
                                    "enum": ["lecture_slides", "textbook", "homework", "notes", "reference", "unknown"],
                                    "description": "Classification of the document type"
                                },
                                "confidence": {
                                    "type": "string",
                                    "enum": ["high", "medium", "low"],
                                    "description": "Confidence level in the classification"
                                },
                                "reasoning": {
                                    "type": "string",
                                    "description": "Brief explanation of why this classification was chosen"
                                }
                            },
                            "required": ["document_type", "confidence", "reasoning"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "structure":
                # JSON schema for course structure
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "course_structure",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "course_title": {"type": "string"},
                                "sections": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "section_title": {"type": "string"},
                                            "section_goal": {"type": "string"},
                                            "subsections": {
                                                "type": "array",
                                                "items": {
                                                    "type": "object",
                                                    "properties": {
                                                        "subsection_title": {"type": "string"},
                                                        "guideline": {"type": "string"},
                                                        "transitional_hook": {"type": "string"},
                                                        "key_terms_for_retrieval": {
                                                            "type": "array",
                                                            "items": {"type": "string"}
                                                        },
                                                        "critical_questions_to_answer": {
                                                            "type": "array",
                                                            "items": {"type": "string"}
                                                        },
                                                        "suggested_content_type": {"type": "string"},
                                                        "enhancement_suggestions": {
                                                            "type": "array",
                                                            "items": {
                                                                "type": "object",
                                                                "properties": {
                                                                    "type": {"type": "string"},
                                                                    "description": {"type": "string"}
                                                                },
                                                                "required": ["type", "description"],
                                                                "additionalProperties": False
                                                            }
                                                        },
                                                        "assessment_prompts": {
                                                            "type": "array",
                                                            "items": {"type": "string"}
                                                        }
                                                    },
                                                    "required": ["subsection_title", "guideline", "transitional_hook", "key_terms_for_retrieval", "critical_questions_to_answer", "suggested_content_type", "enhancement_suggestions", "assessment_prompts"],
                                                    "additionalProperties": False
                                                }
                                            }
                                        },
                                        "required": ["section_title", "section_goal", "subsections"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["course_title", "sections"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "document_intelligence":
                # JSON schema for comprehensive document intelligence analysis
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "document_intelligence",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "document_classification": {
                                    "type": "object",
                                    "properties": {
                                        "type": {
                                            "type": "string",
                                            "enum": ["textbook", "academic_paper", "technical_manual", "lecture_slides", "homework", "notes", "reference", "legal_document", "other"],
                                            "description": "Document type classification"
                                        },
                                        "confidence": {
                                            "type": "string",
                                            "enum": ["high", "medium", "low"],
                                            "description": "Classification confidence level"
                                        },
                                        "domain": {
                                            "type": "string",
                                            "description": "Subject area"
                                        },
                                        "target_audience": {
                                            "type": "string",
                                            "enum": ["students", "researchers", "professionals", "general"],
                                            "description": "Intended target audience"
                                        },
                                        "prerequisite_level": {
                                            "type": "string",
                                            "enum": ["none", "basic", "intermediate", "advanced"],
                                            "description": "Required prerequisite knowledge level"
                                        }
                                    },
                                    "required": ["type", "confidence", "domain", "target_audience", "prerequisite_level"],
                                    "additionalProperties": False
                                },
                                "document_structure": {
                                    "type": "object",
                                    "properties": {
                                        "sections": {
                                            "type": "array",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "id": {"type": "string"},
                                                    "heading": {
                                                        "type": "string",
                                                        "description": "The exact heading/title as it appears in the document"
                                                    },
                                                    "structural_type": {
                                                        "type": "string",
                                                        "enum": ["chapter", "section", "subsection", "part", "appendix", "introduction", "conclusion", "references", "other"],
                                                        "description": "The structural type of this section"
                                                    },
                                                    "hierarchical_level": {
                                                        "type": "integer",
                                                        "minimum": 1,
                                                        "maximum": 6,
                                                        "description": "Hierarchical depth (1=top level, 2=subsection, etc.)"
                                                    },
                                                    "numbering": {
                                                        "type": "string",
                                                        "description": "Any numbering scheme (e.g., '1.1', 'Chapter 1', 'A.1')"
                                                    },
                                                    "label": {"type": "string"},
                                                    "content_category": {
                                                        "type": "string",
                                                        "enum": ["theoretical", "practical", "conceptual", "procedural", "mixed"]
                                                    },
                                                    "difficulty": {
                                                        "type": "string",
                                                        "enum": ["beginner", "intermediate", "advanced", "mixed"]
                                                    },
                                                    "topics": {
                                                        "type": "array",
                                                        "items": {"type": "string"}
                                                    },
                                                    "learning_objectives": {
                                                        "type": "array",
                                                        "items": {"type": "string"}
                                                    },
                                                    "estimated_start_ratio": {
                                                        "type": "number",
                                                        "minimum": 0.0,
                                                        "maximum": 1.0
                                                    },
                                                    "estimated_end_ratio": {
                                                        "type": "number",
                                                        "minimum": 0.0,
                                                        "maximum": 1.0
                                                    }
                                                },
                                                "required": ["id", "heading", "structural_type", "hierarchical_level", "numbering", "label", "content_category", "difficulty", "topics", "learning_objectives", "estimated_start_ratio", "estimated_end_ratio"],
                                                "additionalProperties": False
                                            }
                                        },
                                        "total_sections": {"type": "integer"},
                                        "structure_confidence": {
                                            "type": "string",
                                            "enum": ["high", "medium", "low"]
                                        }
                                    },
                                    "required": ["sections", "total_sections", "structure_confidence"],
                                    "additionalProperties": False
                                },
                                "learning_metadata": {
                                    "type": "object",
                                    "properties": {
                                        "primary_objectives": {
                                            "type": "array",
                                            "items": {"type": "string"}
                                        },
                                        "key_concepts": {
                                            "type": "array",
                                            "items": {"type": "string"}
                                        },
                                        "practical_applications": {
                                            "type": "array",
                                            "items": {"type": "string"}
                                        }
                                    },
                                    "required": ["primary_objectives", "key_concepts", "practical_applications"],
                                    "additionalProperties": False
                                }
                            },
                            "required": ["document_classification", "document_structure", "learning_metadata"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "query_rewriting":
                # JSON schema for query rewriting
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "query_rewriting",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "sub_queries": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "query": {"type": "string"},
                                            "constraints": {
                                                "type": "object",
                                                "properties": {
                                                    "type": {"type": "string"},
                                                    "specific_constraint": {"type": "string"},
                                                    "description": {"type": "string"}
                                                },
                                                "required": ["type", "specific_constraint", "description"],
                                                "additionalProperties": False
                                            },
                                            "weight": {"type": "number"}
                                        },
                                        "required": ["query", "constraints", "weight"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["sub_queries"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "content_classification":
                # JSON schema for content type classification
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "content_classification",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "content_types": {
                                    "type": "array",
                                    "items": {
                                        "type": "string",
                                        "enum": ["mathematical", "proof", "example", "definition", "problem", "empirical", "theoretical", "general"]
                                    }
                                },
                                "confidence": {
                                    "type": "string",
                                    "enum": ["high", "medium", "low"]
                                },
                                "reasoning": {
                                    "type": "string"
                                }
                            },
                            "required": ["content_types", "confidence", "reasoning"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "generalized_preferences":
                # JSON schema for generalized preference extraction
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "generalized_preferences",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "preferences": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "preference_type": {
                                                "type": "string",
                                                "enum": ["section", "content_type", "difficulty", "topic", "source", "document_type", "author", "recency", "writing_style"]
                                            },
                                            "match_strategy": {
                                                "type": "string", 
                                                "enum": ["ai_classification", "semantic"]
                                            },
                                            "target_values": {
                                                "type": "array",
                                                "items": {"type": "string"}
                                            },
                                            "action": {
                                                "type": "string",
                                                "enum": ["include", "exclude", "prioritize", "deprioritize"]
                                            },
                                            "weight": {
                                                "type": "number",
                                                "minimum": 0.0,
                                                "maximum": 1.0
                                            },
                                            "reasoning": {
                                                "type": "string"
                                            }
                                        },
                                        "required": ["preference_type", "match_strategy", "target_values", "action", "weight", "reasoning"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["preferences"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "preference_matching":
                # JSON schema for AI-based preference matching
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "preference_matching",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "matches": {
                                    "type": "boolean",
                                    "description": "Whether the element matches the preference"
                                },
                                "confidence": {
                                    "type": "number",
                                    "minimum": 0,
                                    "maximum": 1,
                                    "description": "Confidence score of the match (0-1)"
                                },
                                "reasoning": {
                                    "type": "string",
                                    "description": "Explanation of why it matches or doesn't match"
                                },
                                "semantic_similarity": {
                                    "type": "number",
                                    "minimum": 0,
                                    "maximum": 1,
                                    "description": "Semantic similarity score if applicable"
                                }
                            },
                            "required": ["matches", "confidence", "reasoning", "semantic_similarity"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "structure_detection":
                # JSON schema for document structure detection
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "structure_detection",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "structural_elements": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "type": {
                                                "type": "string",
                                                "description": "Type of structural element (chapter, section, etc.)"
                                            },
                                            "title": {
                                                "type": "string",
                                                "description": "Title or heading text"
                                            },
                                            "numbering": {
                                                "type": "string",
                                                "description": "Numbering scheme (empty if none)"
                                            },
                                            "start_position": {
                                                "type": "integer",
                                                "minimum": 0,
                                                "description": "Character position where element starts"
                                            },
                                            "level": {
                                                "type": "integer",
                                                "minimum": 1,
                                                "description": "Hierarchical level (1=top level)"
                                            },
                                            "confidence": {
                                                "type": "number",
                                                "minimum": 0,
                                                "maximum": 1,
                                                "description": "Detection confidence score"
                                            }
                                        },
                                        "required": ["type", "title", "numbering", "start_position", "level", "confidence"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["structural_elements"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "batch_chunk_analysis":
                # JSON schema for batch chunk analysis - optimized version of semantic_feature_extraction
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "batch_chunk_analysis",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "chunk_analyses": {
                                    "type": "array",
                                    "description": "Analysis results for each chunk processed in batch",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "chunk_id": {
                                                "type": "integer",
                                                "description": "ID of the analyzed chunk"
                                            },
                                            "semantic_features": {
                                                "type": "array",
                                                "description": "Key semantic features extracted from this chunk",
                                                "items": {
                                                    "type": "object",
                                                    "properties": {
                                                        "feature": {
                                                            "type": "string",
                                                            "description": "The key concept, topic, or feature that best represents semantic meaning"
                                                        },
                                                        "feature_type": {
                                                            "type": "string",
                                                            "enum": ["topic", "concept", "content_type", "difficulty_level", "structural_element", "domain", "category"],
                                                            "description": "The type of semantic feature extracted"
                                                        },
                                                        "confidence": {
                                                            "type": "number",
                                                            "minimum": 0.0,
                                                            "maximum": 1.0,
                                                            "description": "Confidence score for the extracted feature (0.0 to 1.0)"
                                                        }
                                                    },
                                                    "required": ["feature", "feature_type", "confidence"],
                                                    "additionalProperties": False
                                                }
                                            },
                                            "content_types": {
                                                "type": "array",
                                                "items": {"type": "string"},
                                                "description": "Content types found in the chunk"
                                            },
                                            "topics": {
                                                "type": "array",
                                                "items": {"type": "string"}, 
                                                "description": "Topics covered in the chunk"
                                            },
                                            "concepts": {
                                                "type": "array",
                                                "items": {"type": "string"},
                                                "description": "Key concepts in the chunk"
                                            },
                                            "learning_approach": {
                                                "type": "string",
                                                "enum": ["understanding", "memorization", "application", "analysis", "mixed"],
                                                "description": "Suitable learning approach for the chunk"
                                            },
                                            "difficulty": {
                                                "type": "string",
                                                "enum": ["beginner", "intermediate", "advanced", "expert"],
                                                "description": "Difficulty level of the chunk"
                                            }
                                        },
                                        "required": ["chunk_id", "semantic_features", "content_types", "topics", "concepts", "learning_approach", "difficulty"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["chunk_analyses"],
                            "additionalProperties": False
                        }
                    }
                }
            elif schema_type == "document_analysis_enhanced":
                # JSON schema for enhanced document analysis with preference-aware metadata
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "document_analysis_enhanced",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "structural_elements": {
                                    "type": "array",
                                    "description": "Enhanced structural elements with preference relevance",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "category": {"type": "string", "description": "Type of structural element"},
                                            "value": {"type": "string", "description": "Title or description"},
                                            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                                            "relevance_to_preferences": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                                            "position_estimate": {"type": "number", "minimum": 0.0, "maximum": 1.0}
                                        },
                                        "required": ["category", "value", "confidence"],
                                        "additionalProperties": False
                                    }
                                },
                                "content_types": {
                                    "type": "array",
                                    "description": "Enhanced content type classifications",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "category": {"type": "string", "description": "Content type category"},
                                            "value": {"type": "string", "description": "Description of content type"},
                                            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                                            "relevance_to_preferences": {"type": "number", "minimum": 0.0, "maximum": 1.0}
                                        },
                                        "required": ["category", "value", "confidence"],
                                        "additionalProperties": False
                                    }
                                },
                                "topics": {
                                    "type": "array",
                                    "description": "Enhanced topic extractions",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "category": {"type": "string", "description": "Topic domain"},
                                            "value": {"type": "string", "description": "Topic description"},
                                            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                                            "relevance_to_preferences": {"type": "number", "minimum": 0.0, "maximum": 1.0}
                                        },
                                        "required": ["category", "value", "confidence"],
                                        "additionalProperties": False
                                    }
                                },
                                "difficulty_levels": {
                                    "type": "array",
                                    "description": "Enhanced difficulty assessments",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "category": {"type": "string", "description": "Difficulty category"},
                                            "value": {"type": "string", "description": "Difficulty description"},
                                            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                                            "relevance_to_preferences": {"type": "number", "minimum": 0.0, "maximum": 1.0}
                                        },
                                        "required": ["category", "value", "confidence"],
                                        "additionalProperties": False
                                    }
                                },
                                "learning_approaches": {
                                    "type": "array",
                                    "description": "Learning approach classifications for the content",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "category": {"type": "string", "enum": ["understanding", "memorization", "application", "analysis", "mixed"], "description": "Learning approach category"},
                                            "value": {"type": "string", "description": "Description of the learning approach"},
                                            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                                            "relevance_to_preferences": {"type": "number", "minimum": 0.0, "maximum": 1.0}
                                        },
                                        "required": ["category", "value", "confidence"],
                                        "additionalProperties": False
                                    }
                                },
                                "custom_attributes": {
                                    "type": "array",
                                    "description": "Custom attributes relevant to user preferences",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "category": {"type": "string", "description": "Attribute category"},
                                            "value": {"type": "string", "description": "Attribute value"},
                                            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                                            "relevance_to_preferences": {"type": "number", "minimum": 0.0, "maximum": 1.0}
                                        },
                                        "required": ["category", "value", "confidence"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["structural_elements", "content_types", "topics"],
                            "additionalProperties": False
                        }
                    }
                }
            
            else:  # schema_type == "content" (default)
                # JSON schema for educational content
                response_format_param = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "educational_content",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "content": {"type": "string"},
                                "quiz": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "question": {"type": "string"},
                                            "options": {
                                                "type": "array",
                                                "items": {"type": "string"}
                                            },
                                            "answer": {"type": "string"},
                                            "explanations": {
                                                "type": "object",
                                                "description": "Explanations for each quiz option (key: option text, value: explanation)",
                                                "additionalProperties": False
                                            }
                                        },
                                        "required": ["question", "options", "answer"],
                                        "additionalProperties": False
                                    }
                                },
                                "flashcards": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "term": {"type": "string"},
                                            "definition": {"type": "string"}
                                        },
                                        "required": ["term", "definition"],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": ["content", "quiz", "flashcards"],
                            "additionalProperties": False
                        }
                    }
                }
        
        params = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_message},
                {"role": "user", "content": prompt}
            ],
            "response_format": response_format_param,
            "max_tokens": _get_max_tokens_for_schema(schema_type),
        }
        
        response = client.chat.completions.create(**params)
        
        # Extract rate limit information from headers
        rate_limit_info = {
            "requests_remaining": getattr(response, 'headers', {}).get('x-ratelimit-remaining-requests', None),
            "tokens_remaining": getattr(response, 'headers', {}).get('x-ratelimit-remaining-tokens', None),
            "reset_time": getattr(response, 'headers', {}).get('x-ratelimit-reset-requests', None),
            "reset_tokens": getattr(response, 'headers', {}).get('x-ratelimit-reset-tokens', None)
        }
        
        content = response.choices[0].message.content
        
        # Extract token usage information
        usage_info = {
            "prompt_tokens": getattr(response.usage, 'prompt_tokens', 0) if hasattr(response, 'usage') else 0,
            "completion_tokens": getattr(response.usage, 'completion_tokens', 0) if hasattr(response, 'usage') else 0,
            "total_tokens": getattr(response.usage, 'total_tokens', 0) if hasattr(response, 'usage') else 0
        }
        
        # Add usage info to rate limit info
        rate_limit_info.update(usage_info)
        
        return content, rate_limit_info
        
    except Exception as e:
        raise e

def call_anthropic_llm_with_caching(model: str, prompt: str, response_format: str = "json_object", system_message: Optional[str] = None, schema_type: str = "content", use_caching: bool = True, section_structure: dict = None):
    """Call Anthropic API with prompt caching for 80-85% cost reduction
    
    Args:
        model: Anthropic model name
        prompt: The prompt to send
        response_format: "json_object" or "text"
        system_message: Optional system message
        schema_type: "content", "structure", "classification", or "sanitization"
        use_caching: Whether to enable prompt caching
    """
    try:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise Exception("ANTHROPIC_API_KEY environment variable not set")
        
        # Use longer timeout for structure generation models
        timeout = 120.0 if any(x in model for x in ["claude-4-opus", "claude-4-sonnet", "gemini"]) else 30.0
        client = anthropic.Anthropic(api_key=api_key, timeout=timeout)
        
        # Determine system message
        if system_message is None:
            if response_format == "text":
                system_message = "You are a helpful teacher that creates educational content. Always respond with clean, well-formatted text without any JSON structure, quotes, or extra formatting."
            else:
                system_message = "You are a helpful teacher that generates structured JSON objects for building comprehensive courses."
        
        # Split prompt for caching if enabled and it's a content generation request
        cacheable_prefix = ""
        dynamic_content = prompt
        
        if use_caching and schema_type == "content":
            # Define cache boundary markers that separate static from dynamic content
            cache_boundaries = [
                "**SOURCE MATERIALS:**",
                "**CURRENT SUBSECTION:**", 
                "**ENHANCED QUERY:**",
                "**CONTEXT:**",
                "**LEARNING PREFERENCES:**"
            ]
            
            # Find the first boundary that exists in the prompt
            boundary_found = None
            boundary_index = -1
            
            for boundary in cache_boundaries:
                if boundary in prompt:
                    idx = prompt.index(boundary)
                    if boundary_found is None or idx < boundary_index:
                        boundary_found = boundary
                        boundary_index = idx
            
            # Split the prompt if a boundary was found
            if boundary_found and boundary_index > 500:  # Only cache if prefix is substantial
                cacheable_prefix = prompt[:boundary_index].strip()
                dynamic_content = prompt[boundary_index:].strip()
                print(f"    🧠 Prompt caching enabled: {len(cacheable_prefix)} chars cached, {len(dynamic_content)} chars dynamic")
        
        if response_format == "json_object":
            # Use tool calling for structured outputs
            # Use explicit schema_type parameter instead of prompt detection
            if schema_type == "sanitization":
                # Tool definition for user instruction sanitization
                tools = [{
                    "name": "sanitize_user_instructions",
                    "description": "Sanitize and validate user instructions for educational preferences",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "is_valid": {
                                "type": "boolean",
                                "description": "Whether the input contains legitimate educational preferences"
                            },
                            "educational_preferences": {
                                "type": "string",
                                "description": "Cleaned and normalized educational preferences if valid, empty string if invalid"
                            },
                            "rejection_reason": {
                                "type": "string",
                                "description": "Reason for rejection if not valid, empty string if valid"
                            }
                        },
                        "required": ["is_valid", "educational_preferences", "rejection_reason"],
                    }
                }]
                
                system_message = f"{system_message} Use the sanitize_user_instructions tool to validate educational preferences."
            elif schema_type == "preference_parsing":
                # Tool definition for preference parsing
                tools = [{
                    "name": "parse_preferences",
                    "description": "Parse user instructions into structured learning preferences",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "preferences": {
                                "type": "array",
                                "description": "Array of parsed user preferences",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "preference_type": {
                                            "type": "string",
                                            "enum": ["source", "content_type", "learning_style", "section", "difficulty"],
                                            "description": "Type of preference"
                                        },
                                        "action": {
                                            "type": "string",
                                            "enum": ["prioritize", "deprioritize", "include", "exclude"],
                                            "description": "What to do with matched content"
                                        },
                                        "target_values": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                            "description": "Values to match against"
                                        },
                                        "weight": {
                                            "type": "number",
                                            "minimum": 0.0,
                                            "maximum": 1.0,
                                            "description": "Importance of this preference"
                                        },
                                        "match_strategy": {
                                            "type": "string",
                                            "enum": ["ai_classification", "semantic"],
                                            "description": "How to match values"
                                        }
                                    },
                                    "required": ["preference_type", "action", "target_values", "weight", "match_strategy"],
                                        }
                            }
                        },
                        "required": ["preferences"],
                    }
                }]
                
                system_message = f"{system_message} Use the parse_preferences tool to extract learning preferences from user instructions."
            elif schema_type == "classification":
                # Tool definition for document classification
                tools = [{
                    "name": "classify_document",
                    "description": "Classify a document type based on filename and content",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "document_type": {
                                "type": "string",
                                "enum": ["lecture_slides", "textbook", "homework", "notes", "reference", "unknown"],
                                "description": "Classification of the document type"
                            },
                            "confidence": {
                                "type": "string",
                                "enum": ["high", "medium", "low"],
                                "description": "Confidence level in the classification"
                            },
                            "reasoning": {
                                "type": "string",
                                "description": "Brief explanation of why this classification was chosen"
                            }
                        },
                        "required": ["document_type", "confidence", "reasoning"],
                    }
                }]
                
                system_message = f"{system_message} Use the classify_document tool to classify the document type."
            elif schema_type == "preferences":
                # Tool definition for user preference analysis
                tools = [{
                    "name": "analyze_source_preferences",
                    "description": "Analyze user instructions to extract source and content preferences",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "prioritize_sources": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "List of source filenames to prioritize (exact matches)"
                            },
                            "deprioritize_sources": {
                                "type": "array", 
                                "items": {"type": "string"},
                                "description": "List of source filenames to deprioritize (exact matches)"
                            },
                            "prioritize_types": {
                                "type": "array",
                                "items": {"type": "string", "enum": ["textbook", "lecture_slides", "homework", "notes", "reference", "unknown"]},
                                "description": "List of document types to prioritize"
                            },
                            "deprioritize_types": {
                                "type": "array",
                                "items": {"type": "string", "enum": ["textbook", "lecture_slides", "homework", "notes", "reference", "unknown"]},
                                "description": "List of document types to deprioritize"
                            },
                            "boost_factor": {
                                "type": "number",
                                "minimum": 0.05,
                                "maximum": 0.25,
                                "description": "Boost factor for prioritized sources (0.05-0.25)"
                            },
                            "section_requirements": {
                                "type": "object",
                                "properties": {
                                    "specific_sections": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "Specific sections/chapters requested"
                                    },
                                    "section_scope": {
                                        "type": "string",
                                        "enum": ["comprehensive", "specific", "introductory", "advanced"],
                                        "description": "Scope of section coverage requested"
                                    }
                                },
                                "required": ["specific_sections", "section_scope"],
                            },
                            "general_preferences": {
                                "type": "object",
                                "properties": {
                                    "matched_instructions": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "User instructions that were successfully interpreted"
                                    },
                                    "unmatched_instructions": {
                                        "type": "object",
                                        "properties": {
                                            "unclear_parts": {
                                                "type": "array",
                                                "items": {"type": "string"},
                                                "description": "Parts of instructions that were unclear"
                                            },
                                            "suggested_approach": {
                                                "type": "string",
                                                "description": "Suggested approach for unclear instructions"
                                            }
                                        },
                                        "required": ["unclear_parts", "suggested_approach"],
                                    }
                                },
                                "required": ["unmatched_instructions", "suggested_approach"],
                            },
                            "reasoning": {
                                "type": "string",
                                "description": "Explanation of interpretation"
                            }
                        },
                        "required": ["prioritize_sources", "deprioritize_sources", "prioritize_types", "deprioritize_types", "boost_factor", "section_requirements", "general_preferences", "reasoning"],
                    }
                }]
                
                system_message = f"{system_message} Use the analyze_source_preferences tool to extract learning preferences."
            elif schema_type == "document_intelligence":
                # Tool definition for comprehensive document intelligence analysis
                tools = [{
                    "name": "analyze_document_intelligence",
                    "description": "Perform comprehensive document intelligence analysis including classification, structure, and learning metadata",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "document_classification": {
                                "type": "object",
                                "properties": {
                                    "type": {
                                        "type": "string",
                                        "enum": ["textbook", "academic_paper", "technical_manual", "lecture_slides", "homework", "notes", "reference", "legal_document", "other"],
                                        "description": "Document type classification"
                                    },
                                    "confidence": {
                                        "type": "string",
                                        "enum": ["high", "medium", "low"],
                                        "description": "Classification confidence level"
                                    },
                                    "domain": {
                                        "type": "string",
                                        "description": "Subject area (e.g., machine_learning, biology, law, engineering)"
                                    },
                                    "target_audience": {
                                        "type": "string",
                                        "enum": ["students", "researchers", "professionals", "general"],
                                        "description": "Intended target audience"
                                    },
                                    "prerequisite_level": {
                                        "type": "string",
                                        "enum": ["none", "basic", "intermediate", "advanced"],
                                        "description": "Required prerequisite knowledge level"
                                    }
                                },
                                "required": ["type", "confidence", "domain", "target_audience", "prerequisite_level"],
                            },
                            "document_structure": {
                                "type": "object",
                                "properties": {
                                    "total_sections": {
                                        "type": "integer",
                                        "minimum": 1,
                                        "description": "Total number of major sections/chapters"
                                    },
                                    "sections": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "section_id": {
                                                    "type": "string",
                                                    "description": "Normalized section identifier (e.g., 'chapter_1', 'section_3_2', 'part_1')"
                                                },
                                                "original_heading": {
                                                    "type": "string",
                                                    "description": "Original heading text from document"
                                                },
                                                "section_numbering": {
                                                    "type": "string",
                                                    "description": "Original numbering scheme (e.g., '1.1', 'Chapter 1', 'Part I')"
                                                },
                                                "section_type": {
                                                    "type": "string",
                                                    "enum": ["chapter", "section", "subsection", "part", "appendix", "introduction", "conclusion", "other"],
                                                    "description": "Type of section"
                                                },
                                                "hierarchical_level": {
                                                    "type": "integer",
                                                    "minimum": 1,
                                                    "maximum": 6,
                                                    "description": "Depth level in document hierarchy (1=top level, 6=deepest)"
                                                },
                                                "estimated_start_position": {
                                                    "type": "number",
                                                    "minimum": 0,
                                                    "maximum": 1,
                                                    "description": "Estimated position where section starts (0.0 = beginning, 1.0 = end)"
                                                },
                                                "estimated_end_position": {
                                                    "type": "number",
                                                    "minimum": 0,
                                                    "maximum": 1,
                                                    "description": "Estimated position where section ends (0.0 = beginning, 1.0 = end)"
                                                }
                                            },
                                            "required": ["section_id", "original_heading", "section_numbering", "section_type", "hierarchical_level", "estimated_start_position", "estimated_end_position"],
                                        },
                                        "description": "List of identified sections with metadata"
                                    }
                                },
                                "required": ["total_sections", "sections"],
                            },
                            "learning_metadata": {
                                "type": "object",
                                "properties": {
                                    "estimated_reading_time_minutes": {
                                        "type": "integer",
                                        "minimum": 1,
                                        "description": "Estimated reading time in minutes"
                                    },
                                    "difficulty_level": {
                                        "type": "string",
                                        "enum": ["beginner", "intermediate", "advanced", "expert"],
                                        "description": "Overall difficulty level"
                                    },
                                    "prerequisite_concepts": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "List of prerequisite concepts or knowledge areas"
                                    },
                                    "key_topics": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "Main topics covered in the document"
                                    },
                                    "learning_objectives": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "Inferred learning objectives"
                                    }
                                },
                                "required": ["estimated_reading_time_minutes", "difficulty_level", "prerequisite_concepts", "key_topics", "learning_objectives"],
                            }
                        },
                        "required": ["document_classification", "document_structure", "learning_metadata"],
                    }
                }]
                
                system_message = f"{system_message} Use the analyze_document_intelligence tool to perform comprehensive document analysis."
            else:  # schema_type == "content" or default
                # Tool definition for content generation
                tools = [{
                    "name": "generate_educational_content",
                    "description": "Generate structured educational content including main content, quiz questions, and flashcards",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "content": {
                                "type": "string",
                                "description": "The main educational content in markdown format"
                            },
                            "quiz": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "question": {"type": "string"},
                                        "options": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                            "minItems": 4,
                                            "maxItems": 4
                                        },
                                        "answer": {"type": "string"},
                                        "explanations": {
                                            "type": "object",
                                            
                                        }
                                    },
                                    "required": ["question", "options", "answer", "explanations"],
                                }
                            },
                            "flashcards": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "term": {"type": "string"},
                                        "definition": {"type": "string"}
                                    },
                                    "required": ["term", "definition"],
                                }
                            }
                        },
                        "required": ["content", "quiz", "flashcards"],
                    }
                }]
                
                system_message = f"{system_message} Use the generate_educational_content tool to create structured educational data."
            
            # Build message content with caching if applicable
            if use_caching and cacheable_prefix and dynamic_content:
                messages = [{
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": cacheable_prefix,
                            "cache_control": {"type": "ephemeral"}
                        },
                        {
                            "type": "text", 
                            "text": dynamic_content
                        }
                    ]
                }]
            else:
                messages = [{"role": "user", "content": prompt}]
            
            params = {
                "model": model,
                "max_tokens": _get_max_tokens_for_schema(schema_type),
                "system": system_message,
                "messages": messages,
                "tools": tools,
                "tool_choice": {"type": "any"}  # Force tool usage
            }
            
            response = client.messages.create(**params)
            
            # Extract tool use from response
            if response.content and len(response.content) > 0:
                for content_block in response.content:
                    if hasattr(content_block, 'type') and content_block.type == 'tool_use':
                        # Return the tool input as JSON
                        content = json.dumps(content_block.input, ensure_ascii=False, indent=2)
                        break
                else:
                    # Fallback to text content if no tool use found
                    content = response.content[0].text if response.content else ""
            else:
                content = ""
        else:
            # Text format - no tools
            if use_caching and cacheable_prefix and dynamic_content:
                messages = [{
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": cacheable_prefix,
                            "cache_control": {"type": "ephemeral"}
                        },
                        {
                            "type": "text", 
                            "text": dynamic_content
                        }
                    ]
                }]
            else:
                messages = [{"role": "user", "content": prompt}]
                
            params = {
                "model": model,
                "max_tokens": 4000,
                "system": system_message,
                "messages": messages
            }
            
            response = client.messages.create(**params)
            content = response.content[0].text
        
        # Extract token usage information from Anthropic response
        usage_info = {
            "prompt_tokens": getattr(response.usage, 'input_tokens', 0) if hasattr(response, 'usage') else 0,
            "completion_tokens": getattr(response.usage, 'output_tokens', 0) if hasattr(response, 'usage') else 0,
        }
        usage_info["total_tokens"] = usage_info["prompt_tokens"] + usage_info["completion_tokens"]
        
        # Anthropic doesn't provide rate limit info in the same way
        rate_limit_info = {
            "requests_remaining": None,
            "tokens_remaining": None,
            "reset_time": None,
            "reset_tokens": None
        }
        
        # Add usage info to rate limit info
        rate_limit_info.update(usage_info)
        
        return content, rate_limit_info
        
    except anthropic.RateLimitError as e:
        print(f"Anthropic rate limit error: {e}")
        raise e
    except anthropic.APIError as e:
        print(f"Anthropic API error: {e}")
        raise e
    except Exception as e:
        print(f"Anthropic general error: {e}")
        raise e

def call_anthropic_llm(model: str, prompt: str, response_format: str = "json_object", system_message: Optional[str] = None, schema_type: str = "content", section_structure: dict = None):
    """Call Anthropic API with tool calling for structured outputs
    
    Args:
        model: Anthropic model name
        prompt: The prompt to send
        response_format: "json_object" or "text"
        system_message: Optional system message
        schema_type: "content", "structure", "classification", or "sanitization"
    """
    try:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise Exception("ANTHROPIC_API_KEY environment variable not set")
        
        # Use longer timeout for structure generation models
        timeout = 120.0 if any(x in model for x in ["claude-4-opus", "claude-4-sonnet", "gemini"]) else 30.0
        client = anthropic.Anthropic(api_key=api_key, timeout=timeout)
        
        # Determine system message
        if system_message is None:
            if response_format == "text":
                system_message = "You are a helpful teacher that creates educational content. Always respond with clean, well-formatted text without any JSON structure, quotes, or extra formatting."
            else:
                system_message = "You are a helpful teacher that generates structured JSON objects for building comprehensive courses."
        
        if response_format == "json_object":
            # Use tool calling for structured outputs
            # Use explicit schema_type parameter instead of prompt detection
            if schema_type == "sanitization":
                # Tool definition for user instruction sanitization
                tools = [{
                    "name": "sanitize_user_instructions",
                    "description": "Sanitize and validate user instructions for educational preferences",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "is_valid": {
                                "type": "boolean",
                                "description": "Whether the input contains legitimate educational preferences"
                            },
                            "educational_preferences": {
                                "type": "string",
                                "description": "Cleaned and normalized educational preferences if valid, empty string if invalid"
                            },
                            "rejection_reason": {
                                "type": "string",
                                "description": "Reason for rejection if not valid, empty string if valid"
                            }
                        },
                        "required": ["is_valid", "educational_preferences", "rejection_reason"],
                    }
                }]
                
                system_message = f"{system_message} Use the sanitize_user_instructions tool to validate educational preferences."
            elif schema_type == "preference_parsing":
                # Tool definition for preference parsing
                tools = [{
                    "name": "parse_preferences",
                    "description": "Parse user instructions into structured learning preferences",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "preferences": {
                                "type": "array",
                                "description": "Array of parsed user preferences",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "preference_type": {
                                            "type": "string",
                                            "enum": ["source", "content_type", "learning_style", "section", "difficulty"],
                                            "description": "Type of preference"
                                        },
                                        "action": {
                                            "type": "string",
                                            "enum": ["prioritize", "deprioritize", "include", "exclude"],
                                            "description": "What to do with matched content"
                                        },
                                        "target_values": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                            "description": "Values to match against"
                                        },
                                        "weight": {
                                            "type": "number",
                                            "minimum": 0.0,
                                            "maximum": 1.0,
                                            "description": "Importance of this preference"
                                        },
                                        "match_strategy": {
                                            "type": "string",
                                            "enum": ["ai_classification", "semantic"],
                                            "description": "How to match values"
                                        }
                                    },
                                    "required": ["preference_type", "action", "target_values", "weight", "match_strategy"],
                                        }
                            }
                        },
                        "required": ["preferences"],
                    }
                }]
                
                system_message = f"{system_message} Use the parse_preferences tool to extract learning preferences from user instructions."
            elif schema_type == "classification":
                # Tool definition for document classification
                tools = [{
                    "name": "classify_document",
                    "description": "Classify a document type based on filename and content",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "document_type": {
                                "type": "string",
                                "enum": ["lecture_slides", "textbook", "homework", "notes", "reference", "unknown"],
                                "description": "Classification of the document type"
                            },
                            "confidence": {
                                "type": "string",
                                "enum": ["high", "medium", "low"],
                                "description": "Confidence level in the classification"
                            },
                            "reasoning": {
                                "type": "string",
                                "description": "Brief explanation of why this classification was chosen"
                            }
                        },
                        "required": ["document_type", "confidence", "reasoning"],
                    }
                }]
                
                system_message = f"{system_message} Use the classify_document tool to classify the document type."
            elif schema_type == "structure":
                # Tool definition for course structure
                tools = [{
                    "name": "generate_course_structure",
                    "description": "Generate a comprehensive course structure with sections and subsections",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "course_title": {"type": "string", "description": "Course title"},
                            "sections": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "section_title": {"type": "string"},
                                        "section_goal": {"type": "string"},
                                        "subsections": {
                                            "type": "array",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "subsection_title": {"type": "string"},
                                                    "guideline": {"type": "string"},
                                                    "transitional_hook": {"type": "string"},
                                                    "key_terms_for_retrieval": {
                                                        "type": "array",
                                                        "items": {"type": "string"}
                                                    },
                                                    "critical_questions_to_answer": {
                                                        "type": "array",
                                                        "items": {"type": "string"}
                                                    },
                                                    "suggested_content_type": {"type": "string"},
                                                    "enhancement_suggestions": {
                                                        "type": "array",
                                                        "items": {
                                                            "type": "object",
                                                            "properties": {
                                                                "type": {"type": "string"},
                                                                "description": {"type": "string"}
                                                            },
                                                            "required": ["type", "description"],
                                                        }
                                                    },
                                                    "assessment_prompts": {
                                                        "type": "array",
                                                        "items": {"type": "string"}
                                                    }
                                                },
                                                "required": ["subsection_title", "guideline", "transitional_hook", "key_terms_for_retrieval", "critical_questions_to_answer", "suggested_content_type", "enhancement_suggestions", "assessment_prompts"],
                                                                }
                                        }
                                    },
                                    "required": ["section_title", "section_goal", "subsections"],
                                        }
                            }
                        },
                        "required": ["course_title", "sections"],
                    }
                }]
                
                system_message = f"{system_message} Use the generate_course_structure tool to create structured course data."
            elif schema_type == "document_intelligence":
                # Tool definition for comprehensive document intelligence analysis
                tools = [{
                    "name": "analyze_document_intelligence",
                    "description": "Perform comprehensive document intelligence analysis including classification, structure, and learning metadata",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "document_classification": {
                                "type": "object",
                                "properties": {
                                    "type": {
                                        "type": "string",
                                        "enum": ["textbook", "academic_paper", "technical_manual", "lecture_slides", "homework", "notes", "reference", "legal_document", "other"],
                                        "description": "Document type classification"
                                    },
                                    "confidence": {
                                        "type": "string",
                                        "enum": ["high", "medium", "low"],
                                        "description": "Classification confidence level"
                                    },
                                    "domain": {
                                        "type": "string",
                                        "description": "Subject area (e.g., machine_learning, biology, law, engineering)"
                                    },
                                    "target_audience": {
                                        "type": "string",
                                        "enum": ["students", "researchers", "professionals", "general"],
                                        "description": "Intended target audience"
                                    },
                                    "prerequisite_level": {
                                        "type": "string",
                                        "enum": ["none", "basic", "intermediate", "advanced"],
                                        "description": "Required prerequisite knowledge level"
                                    }
                                },
                                "required": ["type", "confidence", "domain", "target_audience", "prerequisite_level"],
                            },
                            "document_structure": {
                                "type": "object",
                                "properties": {
                                    "sections": {
                                        "type": "array",
                                        "description": "Structural sections of the document (chapters, sections, parts, etc.)",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "id": {
                                                    "type": "string",
                                                    "description": "Unique section identifier"
                                                },
                                                "heading": {
                                                    "type": "string",
                                                    "description": "The exact heading/title as it appears in the document"
                                                },
                                                "structural_type": {
                                                    "type": "string",
                                                    "enum": ["chapter", "section", "subsection", "part", "appendix", "introduction", "conclusion", "references", "other"],
                                                    "description": "The structural type of this section"
                                                },
                                                "hierarchical_level": {
                                                    "type": "integer",
                                                    "description": "Hierarchical depth (1=top level, 2=subsection, etc.)"
                                                },
                                                "numbering": {
                                                    "type": "string",
                                                    "description": "Any numbering scheme (e.g., '1.1', 'Chapter 1', 'A.1')"
                                                },
                                                "label": {
                                                    "type": "string",
                                                    "description": "Human-readable section title"
                                                },
                                                "content_category": {
                                                    "type": "string",
                                                    "enum": ["theoretical", "practical", "conceptual", "procedural", "mixed"],
                                                    "description": "Content categorization"
                                                },
                                                "difficulty": {
                                                    "type": "string",
                                                    "enum": ["beginner", "intermediate", "advanced", "mixed"],
                                                    "description": "Content difficulty level"
                                                },
                                                "topics": {
                                                    "type": "array",
                                                    "items": {"type": "string"},
                                                    "description": "Key topics covered in this section"
                                                },
                                                "learning_objectives": {
                                                    "type": "array",
                                                    "items": {"type": "string"},
                                                    "description": "Learning objectives for this section"
                                                },
                                                "estimated_start_ratio": {
                                                    "type": "number",
                                                    "minimum": 0.0,
                                                    "maximum": 1.0,
                                                    "description": "Estimated start position as ratio of document"
                                                },
                                                "estimated_end_ratio": {
                                                    "type": "number",
                                                    "minimum": 0.0,
                                                    "maximum": 1.0,  
                                                    "description": "Estimated end position as ratio of document"
                                                }
                                            },
                                            "required": ["id", "heading", "structural_type", "hierarchical_level", "numbering", "label", "content_category", "difficulty", "topics", "learning_objectives", "estimated_start_ratio", "estimated_end_ratio"],
                                                        }
                                    },
                                    "total_sections": {
                                        "type": "integer",
                                        "description": "Total number of sections identified"
                                    },
                                    "structure_confidence": {
                                        "type": "string",
                                        "enum": ["high", "medium", "low"],
                                        "description": "Confidence in structure analysis"
                                    }
                                },
                                "required": ["sections", "total_sections", "structure_confidence"],
                                },
                            "learning_metadata": {
                                "type": "object",
                                "properties": {
                                    "primary_objectives": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "Main learning objectives of the document"
                                    },
                                    "key_concepts": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "Key concepts covered"
                                    },
                                    "practical_applications": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "Practical applications mentioned"
                                    }
                                },
                                "required": ["primary_objectives", "key_concepts", "practical_applications"],
                                }
                        },
                        "required": ["document_classification", "document_structure", "learning_metadata"],
                    }
                }]
                
                system_message = f"{system_message} Use the analyze_document_intelligence tool to perform comprehensive document analysis."
            else:  # schema_type == "content" (default)
                # Tool definition for educational content
                tools = [{
                    "name": "generate_educational_content",
                    "description": "Generate educational content with quiz questions and flashcards",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "content": {"type": "string", "description": "Educational content in markdown format"},
                            "quiz": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "question": {"type": "string"},
                                        "options": {"type": "array", "items": {"type": "string"}},
                                        "answer": {"type": "string"},
                                        "explanations": {
                                            "type": "object",
                                            "description": "Explanations for each quiz option (key: option text, value: explanation)",
                                            
                                        }
                                    },
                                    "required": ["question", "options", "answer", "explanations"],
                                }
                            },
                            "flashcards": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "term": {"type": "string"},
                                        "definition": {"type": "string"}
                                    },
                                    "required": ["term", "definition"],
                                }
                            }
                        },
                        "required": ["content", "quiz", "flashcards"],
                    }
                }]
                
                system_message = f"{system_message} Use the generate_educational_content tool to create structured educational data."
            
            params = {
                "model": model,
                "max_tokens": _get_max_tokens_for_schema(schema_type),
                "system": system_message,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "tools": tools,
                "tool_choice": {"type": "any"}  # Force tool usage
            }
            
            response = client.messages.create(**params)
            
            # Extract tool use from response
            if response.content and len(response.content) > 0:
                for content_block in response.content:
                    if hasattr(content_block, 'type') and content_block.type == 'tool_use':
                        # Return the tool input as JSON
                        content = json.dumps(content_block.input, ensure_ascii=False, indent=2)
                        break
                else:
                    # Fallback to text content if no tool use found
                    content = response.content[0].text if response.content else ""
            else:
                content = ""
        else:
            # For text responses, use regular generation
            formatted_prompt = prompt
            
            params = {
                "model": model,
                "max_tokens": 4000,
                "system": system_message,
                "messages": [
                    {"role": "user", "content": formatted_prompt}
                ]
            }
            
            response = client.messages.create(**params)
            content = response.content[0].text
        
        # Extract token usage information from Anthropic response
        usage_info = {
            "prompt_tokens": getattr(response.usage, 'input_tokens', 0) if hasattr(response, 'usage') else 0,
            "completion_tokens": getattr(response.usage, 'output_tokens', 0) if hasattr(response, 'usage') else 0,
        }
        usage_info["total_tokens"] = usage_info["prompt_tokens"] + usage_info["completion_tokens"]
        
        # Anthropic doesn't provide rate limit info in the same way
        rate_limit_info = {
            "requests_remaining": None,
            "tokens_remaining": None,
            "reset_time": None,
            "reset_tokens": None
        }
        
        # Add usage info to rate limit info
        rate_limit_info.update(usage_info)
        
        return content, rate_limit_info
        
    except Exception as e:
        raise e

def call_google_llm(model: str, prompt: str, response_format: str = "json_object", system_message: Optional[str] = None, schema_type: str = "content", pdf_data: Optional[bytes] = None, thinking_budget: Optional[int] = None, section_structure: dict = None):
    """Call Google Gemini API with function calling for structured responses
    
    Args:
        model: Google Gemini model name
        prompt: The prompt to send
        response_format: "json_object" or "text"
        system_message: Optional system message
        schema_type: "content", "structure", "classification", or "sanitization"
        thinking_budget: Optional thinking budget (0=off, 1-24576=on, -1=model decides). Only for Flash models.
    """
    try:
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise Exception("GOOGLE_API_KEY environment variable not set")
        
        # Configure API key
        genai.configure(api_key=api_key)
        
        # Initialize the new google-genai client for thinking configuration
        from google import genai as new_genai
        from google.genai import types as genai_types
        new_client = new_genai.Client()
        
        # Use function calling for structured JSON responses to ensure valid syntax
        if response_format == "json_object":
            # Use explicit schema_type parameter instead of prompt detection
            if schema_type == "sanitization":
                # Define function declaration for user instruction sanitization
                sanitize_func = genai.types.FunctionDeclaration(
                    name="sanitize_user_instructions",
                    description="Sanitize and validate user instructions for educational preferences",
                    parameters={
                        "type": "object",
                        "properties": {
                            "is_valid": {
                                "type": "boolean",
                                "description": "Whether the input contains legitimate educational preferences"
                            },
                            "educational_preferences": {
                                "type": "string",
                                "description": "Cleaned and normalized educational preferences if valid, empty string if invalid"
                            },
                            "rejection_reason": {
                                "type": "string",
                                "description": "Reason for rejection if not valid, empty string if valid"
                            }
                        },
                        "required": ["is_valid", "educational_preferences", "rejection_reason"],
                    }
                )
                tool = genai.types.Tool(function_declarations=[sanitize_func])
                function_name = "sanitize_user_instructions"
                
            elif schema_type == "classification":
                # Define function declaration for document classification
                classify_func = genai.types.FunctionDeclaration(
                    name="classify_document",
                    description="Classify a document type based on filename and content",
                    parameters={
                        "type": "object",
                        "properties": {
                            "document_type": {
                                "type": "string",
                                "enum": ["lecture_slides", "textbook", "homework", "notes", "reference", "unknown"],
                                "description": "Classification of the document type"
                            },
                            "confidence": {
                                "type": "string",
                                "enum": ["high", "medium", "low"],
                                "description": "Confidence level in the classification"
                            },
                            "reasoning": {
                                "type": "string",
                                "description": "Brief explanation of why this classification was chosen"
                            }
                        },
                        "required": ["document_type", "confidence", "reasoning"],
                    }
                )
                tool = genai.types.Tool(function_declarations=[classify_func])
                function_name = "classify_document"
                
            elif schema_type == "structure":
                # Define function declaration for course structure generation
                generate_structure_func = genai.types.FunctionDeclaration(
                    name="generate_course_structure",
                    description="Generate a comprehensive course structure with sections and subsections",
                    parameters={
                        "type": "object",
                        "properties": {
                            "course_title": {
                                "type": "string",
                                "description": "Clear, descriptive title that captures the essence of the course"
                            },
                            "sections": {
                                "type": "array",
                                "description": "Array of course sections",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "section_title": {"type": "string", "description": "Section title"},
                                        "section_goal": {"type": "string", "description": "Learning objective for this section"},
                                        "subsections": {
                                            "type": "array",
                                            "description": "Array of subsections",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "subsection_title": {"type": "string", "description": "Subsection title"},
                                                    "guideline": {"type": "string", "description": "Learning directive for this subsection"},
                                                    "transitional_hook": {"type": "string", "description": "Narrative link to previous subsection"},
                                                    "key_terms_for_retrieval": {
                                                        "type": "array",
                                                        "items": {"type": "string"},
                                                        "description": "Critical keywords for RAG"
                                                    },
                                                    "critical_questions_to_answer": {
                                                        "type": "array", 
                                                        "items": {"type": "string"},
                                                        "description": "Essential questions to address"
                                                    },
                                                    "suggested_content_type": {"type": "string", "description": "Content type from taxonomy"},
                                                    "enhancement_suggestions": {
                                                        "type": "array",
                                                        "items": {
                                                            "type": "object",
                                                            "properties": {
                                                                "type": {"type": "string", "description": "Enhancement type"},
                                                                "description": {"type": "string", "description": "Enhancement description"}
                                                            },
                                                            "required": ["type", "description"],
                                                        }
                                                    },
                                                    "assessment_prompts": {
                                                        "type": "array",
                                                        "items": {"type": "string"},
                                                        "description": "Prompts for quiz generation"
                                                    }
                                                },
                                                "required": ["subsection_title", "guideline", "transitional_hook", "key_terms_for_retrieval", "critical_questions_to_answer", "suggested_content_type", "enhancement_suggestions", "assessment_prompts"],
                                                                }
                                        }
                                    },
                                    "required": ["section_title", "section_goal", "subsections"],
                                        }
                            }
                        },
                        "required": ["course_title", "sections"],
                    }
                )
                
                # Create the tool
                tool = genai.types.Tool(function_declarations=[generate_structure_func])
                function_name = "generate_course_structure"
            elif schema_type == "document_intelligence":
                # Define function declaration for comprehensive document intelligence analysis
                intelligence_func = genai.types.FunctionDeclaration(
                    name="analyze_document_intelligence",
                    description="Perform comprehensive document intelligence analysis including classification, structure, and learning metadata",
                    parameters={
                        "type": "object",
                        "properties": {
                            "document_classification": {
                                "type": "object",
                                "properties": {
                                    "type": {
                                        "type": "string",
                                        "enum": ["textbook", "academic_paper", "technical_manual", "lecture_slides", "homework", "notes", "reference", "legal_document", "other"],
                                        "description": "Document type classification"
                                    },
                                    "confidence": {
                                        "type": "string",
                                        "enum": ["high", "medium", "low"],
                                        "description": "Classification confidence level"
                                    },
                                    "domain": {
                                        "type": "string",
                                        "description": "Subject area (e.g., machine_learning, biology, law, engineering)"
                                    },
                                    "target_audience": {
                                        "type": "string",
                                        "enum": ["students", "researchers", "professionals", "general"],
                                        "description": "Intended target audience"
                                    },
                                    "prerequisite_level": {
                                        "type": "string",
                                        "enum": ["none", "basic", "intermediate", "advanced"],
                                        "description": "Required prerequisite knowledge level"
                                    }
                                },
                                "required": ["type", "confidence", "domain", "target_audience", "prerequisite_level"],
                            },
                            "document_structure": {
                                "type": "object",
                                "properties": {
                                    "sections": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "id": {"type": "string"},
                                                "heading": {
                                                    "type": "string",
                                                    "description": "The exact heading/title as it appears in the document"
                                                },
                                                "structural_type": {
                                                    "type": "string",
                                                    "enum": ["chapter", "section", "subsection", "part", "appendix", "introduction", "conclusion", "references", "other"],
                                                    "description": "The structural type of this section"
                                                },
                                                "hierarchical_level": {
                                                    "type": "integer",
                                                    "description": "Hierarchical depth (1=top level, 2=subsection, etc.)"
                                                },
                                                "numbering": {
                                                    "type": "string",
                                                    "description": "Any numbering scheme (e.g., '1.1', 'Chapter 1', 'A.1')"
                                                },
                                                "label": {"type": "string"},
                                                "content_category": {
                                                    "type": "string",
                                                    "enum": ["theoretical", "practical", "conceptual", "procedural", "mixed"]
                                                },
                                                "difficulty": {
                                                    "type": "string",
                                                    "enum": ["beginner", "intermediate", "advanced", "mixed"]
                                                },
                                                "topics": {
                                                    "type": "array",
                                                    "items": {"type": "string"}
                                                },
                                                "learning_objectives": {
                                                    "type": "array",
                                                    "items": {"type": "string"}
                                                },
                                                "estimated_start_ratio": {
                                                    "type": "number",
                                                    "description": "Estimated start position as ratio of document (0.0 to 1.0)"
                                                },
                                                "estimated_end_ratio": {
                                                    "type": "number", 
                                                    "description": "Estimated end position as ratio of document (0.0 to 1.0)"
                                                }
                                            },
                                            "required": ["id", "heading", "structural_type", "hierarchical_level", "numbering", "label", "content_category", "difficulty", "topics", "learning_objectives", "estimated_start_ratio", "estimated_end_ratio"]
                                        }
                                    },
                                    "total_sections": {"type": "integer"},
                                    "structure_confidence": {
                                        "type": "string",
                                        "enum": ["high", "medium", "low"]
                                    }
                                },
                                "required": ["sections", "total_sections", "structure_confidence"]
                            },
                            "learning_metadata": {
                                "type": "object",
                                "properties": {
                                    "primary_objectives": {
                                        "type": "array",
                                        "items": {"type": "string"}
                                    },
                                    "key_concepts": {
                                        "type": "array",
                                        "items": {"type": "string"}
                                    },
                                    "practical_applications": {
                                        "type": "array",
                                        "items": {"type": "string"}
                                    }
                                },
                                "required": ["primary_objectives", "key_concepts", "practical_applications"]
                            }
                        },
                        "required": ["document_classification", "document_structure", "learning_metadata"],
                    }
                )
                
                # Create the tool
                tool = genai.types.Tool(function_declarations=[intelligence_func])
                function_name = "analyze_document_intelligence"
            elif schema_type == "structure_detection":
                # Define function declaration for document structure detection
                detect_structure_func = genai.types.FunctionDeclaration(
                    name="detect_document_structure",
                    description="Analyze document and identify all structural elements with positions and hierarchy",
                    parameters={
                        "type": "object",
                        "properties": {
                            "structural_elements": {
                                "type": "array",
                                "description": "List of all structural elements found in the document",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "type": {
                                            "type": "string",
                                            "description": "Type of structural element (chapter, section, subsection, part, heading, etc.)"
                                        },
                                        "title": {
                                            "type": "string",
                                            "description": "The exact title or heading text"
                                        },
                                        "numbering": {
                                            "type": "string",
                                            "description": "Numbering scheme (e.g., '1', '3.2', 'III', 'A.1') or empty string if none"
                                        },
                                        "start_position": {
                                            "type": "integer",
                                            "description": "Character position where this structural element begins in the document"
                                        },
                                        "level": {
                                            "type": "integer",
                                            "description": "Hierarchical level (1=top level like chapters, 2=sections, 3=subsections, etc.)"
                                        },
                                        "confidence": {
                                            "type": "number",
                                            "description": "Confidence score (0.0-1.0) for this structural element detection"
                                        }
                                    },
                                    "required": ["type", "title", "numbering", "start_position", "level", "confidence"]
                                }
                            }
                        },
                        "required": ["structural_elements"],
                    }
                )
                
                # Create the tool
                tool = genai.types.Tool(function_declarations=[detect_structure_func])
                function_name = "detect_document_structure"
            else:  # schema_type == "content" (default)
                # Define function declaration for educational content generation
                generate_content_func = genai.types.FunctionDeclaration(
                    name="generate_educational_content",
                    description="Generate educational content with quiz questions and flashcards in a structured format",
                    parameters={
                        "type": "object",
                        "properties": {
                            "content": {
                                "type": "string",
                                "description": "The main educational content in markdown format, starting with ## title"
                            },
                            "quiz": {
                                "type": "array",
                                "description": "Array of quiz questions",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "question": {"type": "string", "description": "The quiz question"},
                                        "options": {
                                            "type": "array", 
                                            "items": {"type": "string"},
                                            "description": "Array of 4 answer options"
                                        },
                                        "answer": {"type": "string", "description": "The correct answer"},
                                        "explanations": {
                                            "type": "object",
                                            "description": "Explanations for each quiz option (key: option text, value: explanation)",
                                            
                                        }
                                    },
                                    "required": ["question", "options", "answer", "explanations"],
                                }
                            },
                            "flashcards": {
                                "type": "array",
                                "description": "Array of flashcards",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "term": {"type": "string", "description": "The term or concept"},
                                        "definition": {"type": "string", "description": "The definition or explanation"}
                                    },
                                    "required": ["term", "definition"],
                                }
                            }
                        },
                        "required": ["content", "quiz", "flashcards"],
                    }
                )
                
                # Create the tool
                tool = genai.types.Tool(function_declarations=[generate_content_func])
                function_name = "generate_educational_content"
            
            # Create the generative model with function calling
            gemini_model = genai.GenerativeModel(model, tools=[tool])
            
            # System instruction for function calling
            if schema_type == "structure":
                system_instruction = system_message or "You are a world-class instructional designer. Use the generate_course_structure function to create comprehensive course structures."
            elif schema_type == "sanitization":
                system_instruction = system_message or "You are an educational content filter. Use the sanitize_user_instructions function to validate educational preferences."
            elif schema_type == "classification":
                system_instruction = system_message or "You are a document classifier. Use the classify_document function to classify document types."
            elif schema_type == "document_intelligence":
                system_instruction = system_message or "You are an expert document analyst. Use the analyze_document_intelligence function to perform comprehensive document analysis including classification, semantic structure, and learning metadata."
            else:  # content
                system_instruction = system_message or "You are a world-class educational content creator. Use the generate_educational_content function to create structured educational content with quiz questions and flashcards."
            
            # Prepare content for generation
            content_parts = [f"{system_instruction}\n\n{prompt}"]
            
            # Add PDF data if provided
            if pdf_data:
                import base64
                pdf_base64 = base64.b64encode(pdf_data).decode('utf-8')
                content_parts.insert(0, {
                    "mime_type": "application/pdf",
                    "data": pdf_base64
                })
            
            # Generate content with function calling - FORCE function calling with ANY mode
            response = gemini_model.generate_content(
                content_parts,
                tool_config=genai.protos.ToolConfig(
                    function_calling_config=genai.protos.FunctionCallingConfig(
                        mode=genai.protos.FunctionCallingConfig.Mode.ANY,
                        allowed_function_names=[function_name]
                    )
                )
            )
            
            # Extract function call arguments
            if response.candidates and response.candidates[0].content.parts:
                part = response.candidates[0].content.parts[0]
                if hasattr(part, 'function_call') and part.function_call:
                    # Convert function call arguments to JSON
                    function_args = {}
                    
                    # Handle the function call arguments more robustly
                    if hasattr(part.function_call, 'args'):
                        for key, value in part.function_call.args.items():
                            function_args[key] = _extract_value_from_proto(value)
                    
                    # Return the structured JSON
                    content = json.dumps(function_args, ensure_ascii=False, indent=2)
                else:
                    # Fallback if no function call
                    content = response.text if hasattr(response, 'text') else str(response)
            else:
                content = response.text if hasattr(response, 'text') else str(response)
        
        else:
            # For text responses, use regular generation
            system_message = system_message or "You are a helpful teacher that creates educational content. Always respond with clean, well-formatted text without any JSON structure, quotes, or extra formatting."
            
            # Prepare content for generation
            content_parts = [f"{system_message}\n\n{prompt}"]
            
            # Add PDF data if provided
            if pdf_data:
                import base64
                pdf_base64 = base64.b64encode(pdf_data).decode('utf-8')
                print(f"[debug] Google LLM: Adding PDF data, base64 length: {len(pdf_base64)}")
                
                # Create the correct format for Gemini API
                pdf_part = {
                    "mime_type": "application/pdf",
                    "data": pdf_base64
                }
                
                # Replace the content parts to have PDF first, then text prompt
                content_parts = [pdf_part, f"{system_message}\n\n{prompt}"]
                print(f"[debug] Google LLM: Content parts structure: {len(content_parts)} parts")
            
            print(f"[debug] Google LLM: Calling generate_content with model {model}")
            
            # Configure the model with appropriate settings for PDF processing
            generation_config = genai.types.GenerationConfig(
                temperature=0.1,
                max_output_tokens=_get_max_tokens_for_schema(schema_type),
            )
            
            gemini_model = genai.GenerativeModel(
                model_name=model,
                generation_config=generation_config
            )
            
            try:
                print(f"[debug] Google LLM: About to call generate_content...")
                import time
                start_time = time.time()
                
                # Use the newer client API for thinking configuration support
                if thinking_budget is not None and "flash" in model.lower():
                    # Use the new client API with thinking configuration
                    config = genai_types.GenerateContentConfig(
                        thinking_config=genai_types.ThinkingConfig(
                            thinking_budget=thinking_budget
                        )
                    )
                    response = new_client.models.generate_content(
                        model=model,
                        contents=content_parts,
                        config=config
                    )
                else:
                    # Use the traditional GenerativeModel for non-thinking requests
                    response = gemini_model.generate_content(
                        content_parts,
                        request_options={'timeout': 120}  # 2 minute timeout
                    )
                
                elapsed = time.time() - start_time
                print(f"[debug] Google LLM: Response received after {elapsed:.2f}s, extracting text...")
                
                # Check if response has text attribute
                if hasattr(response, 'text') and response.text:
                    content = response.text
                    print(f"[debug] Google LLM: Extracted text length: {len(content)} chars")
                    print(f"[debug] Google LLM: First 200 chars: {repr(content[:200])}")
                elif hasattr(response, 'candidates') and response.candidates:
                    print(f"[debug] Google LLM: No direct text, checking candidates...")
                    candidate = response.candidates[0]
                    if hasattr(candidate, 'content') and candidate.content:
                        if hasattr(candidate.content, 'parts') and candidate.content.parts:
                            content = candidate.content.parts[0].text
                            print(f"[debug] Google LLM: Extracted from candidate parts: {len(content)} chars")
                        else:
                            content = str(candidate.content)
                            print(f"[debug] Google LLM: Converted candidate content to string: {len(content)} chars")
                    else:
                        print(f"[debug] Google LLM: Candidate has no content")
                        content = ""
                else:
                    print(f"[debug] Google LLM: Response has no text attribute, response object: {type(response)}")
                    print(f"[debug] Google LLM: Response attributes: {[attr for attr in dir(response) if not attr.startswith('_')]}")
                    if hasattr(response, 'prompt_feedback'):
                        print(f"[debug] Google LLM: Prompt feedback: {response.prompt_feedback}")
                    content = ""
                    
            except Exception as e:
                print(f"[error] Google LLM: Error during content generation: {e}")
                print(f"[error] Google LLM: Error type: {type(e)}")
                import traceback
                print(f"[error] Google LLM: Full traceback: {traceback.format_exc()}")
                raise
        
        # Extract token usage information from Google response
        usage_info = {
            "prompt_tokens": getattr(response.usage_metadata, 'prompt_token_count', 0) if hasattr(response, 'usage_metadata') else 0,
            "completion_tokens": getattr(response.usage_metadata, 'candidates_token_count', 0) if hasattr(response, 'usage_metadata') else 0,
        }
        usage_info["total_tokens"] = usage_info["prompt_tokens"] + usage_info["completion_tokens"]
        
        # Google doesn't provide rate limit info in the same way
        rate_limit_info = {
            "requests_remaining": None,
            "tokens_remaining": None,
            "reset_time": None,
            "reset_tokens": None
        }
        
        # Add usage info to rate limit info
        rate_limit_info.update(usage_info)
        
        return content, rate_limit_info
        
    except Exception as e:
        raise e

def _extract_value_from_proto(value):
    """Helper function to extract values from protobuf structures"""
    # Handle different protobuf value types
    if hasattr(value, 'string_value'):
        return value.string_value
    elif hasattr(value, 'number_value'):
        return value.number_value
    elif hasattr(value, 'bool_value'):
        return value.bool_value
    elif hasattr(value, 'list_value'):
        # Handle arrays
        result = []
        if hasattr(value.list_value, 'values'):
            for item in value.list_value.values:
                result.append(_extract_value_from_proto(item))
        return result
    elif hasattr(value, 'struct_value'):
        # Handle objects
        result = {}
        if hasattr(value.struct_value, 'fields'):
            for obj_key, obj_value in value.struct_value.fields.items():
                result[obj_key] = _extract_value_from_proto(obj_value)
        return result
    else:
        # Handle proto.marshal types and other complex objects
        try:
            # Check if it's a string (simple case)
            if isinstance(value, str):
                return value
            
            # Check if it's a RepeatedComposite (list-like)
            elif str(type(value)) == "<class 'proto.marshal.collections.repeated.RepeatedComposite'>":
                result = []
                for item in value:
                    result.append(_extract_value_from_proto(item))
                return result
            
            # Check if it's a MapComposite (dict-like)
            elif str(type(value)) == "<class 'proto.marshal.collections.maps.MapComposite'>":
                result = {}
                # MapComposite objects can be converted to dict
                for k, v in value.items():
                    result[k] = _extract_value_from_proto(v)
                return result
            
            # Generic handling for dict-like objects
            elif hasattr(value, 'items'):
                result = {}
                for k, v in value.items():
                    result[k] = _extract_value_from_proto(v)
                return result
            
            # Generic handling for list-like objects (but not strings)
            elif hasattr(value, '__iter__') and not isinstance(value, (str, bytes)):
                result = []
                for item in value:
                    result.append(_extract_value_from_proto(item))
                return result
            
            # Try accessing _pb attribute for protobuf messages
            elif hasattr(value, '_pb'):
                pb = value._pb
                if hasattr(pb, 'fields'):
                    result = {}
                    for field_key, field_value in pb.fields.items():
                        result[field_key] = _extract_value_from_proto(field_value)
                    return result
                elif hasattr(pb, 'values'):
                    result = []
                    for item in pb.values:
                        result.append(_extract_value_from_proto(item))
                    return result
            
            # Try to extract numeric values more carefully
            if isinstance(value, (int, float)):
                return value
            
            # Check if it's a numeric value in string form
            value_str = str(value)
            try:
                # Try to parse as float
                if '.' in value_str:
                    return float(value_str)
                else:
                    return int(value_str)
            except (ValueError, TypeError):
                pass
            
            # Final fallback to string representation
            return value_str
                
        except Exception as e:
            # Ultimate fallback - convert to string
            value_str = str(value)
            print(f"[debug] _extract_value_from_proto fallback for {type(value)}: {value_str[:100]}... (error: {e})")
            return value_str

def call_llm_sync(model: str, prompt: str, response_format: str = "json_object", llm_logger=None, schema_type: str = "content", pdf_data: Optional[bytes] = None, thinking_budget: Optional[int] = None, section_structure: dict = None):
    """Call LLM synchronously with rate limit tracking
    
    Args:
        model: Model name
        prompt: The prompt to send
        response_format: "json_object" or "text"
        llm_logger: Logger instance
        schema_type: "content", "structure", "classification", or "sanitization"
    """
    try:
        # Determine which provider to use for this model
        provider = get_provider_for_model(model)
        
        # Log the input using the global llm_logger
        if llm_logger:
            llm_logger.info("=" * 80)
            llm_logger.info("🤖 LLM CALL START")
            llm_logger.info(f"Model: {model}")
            llm_logger.info(f"Provider: {provider}")
            llm_logger.info(f"Response Format: {response_format}")
            llm_logger.info(f"Schema Type: {schema_type}")
            llm_logger.info(f"Prompt Length: {len(prompt)} characters")
            llm_logger.info("=" * 80)
            llm_logger.info("PROMPT:")
            llm_logger.info(prompt)
            llm_logger.info("=" * 80)
        
        # Call the appropriate provider
        if provider == "anthropic":
            # Use caching for content generation to achieve 80-85% cost reduction
            use_caching = schema_type == "content"
            content, rate_limit_info = call_anthropic_llm_with_caching(model, prompt, response_format, schema_type=schema_type, use_caching=use_caching)
        elif provider == "openai":
            content, rate_limit_info = call_openai_llm(model, prompt, response_format, schema_type=schema_type, section_structure=section_structure)
        elif provider == "google":
            content, rate_limit_info = call_google_llm(model, prompt, response_format, schema_type=schema_type, pdf_data=pdf_data, thinking_budget=thinking_budget)
        else:
            # Default to OpenAI for unknown providers
            content, rate_limit_info = call_openai_llm(model, prompt, response_format, schema_type=schema_type, section_structure=section_structure)
        
        # Track cost based on provider and token usage
        try:
            prompt_tokens = rate_limit_info.get("prompt_tokens", 0)
            completion_tokens = rate_limit_info.get("completion_tokens", 0)
            
            if provider == "anthropic":
                track_anthropic_call(model, prompt_tokens, completion_tokens, success=True)
            elif provider == "openai":
                track_openai_call(model, prompt_tokens, completion_tokens, success=True)
            elif provider == "google":
                track_google_call(model, prompt_tokens, completion_tokens, success=True)
        except Exception as e:
            # Don't let cost tracking errors break the LLM call
            if llm_logger:
                llm_logger.warning(f"Cost tracking failed: {e}")
        
        # Log the raw output
        if llm_logger:
            llm_logger.info("🤖 LLM RAW OUTPUT:")
            llm_logger.info(f"Raw Content: {repr(content)}")
            llm_logger.info(f"Content Length: {len(content)} chars")
            llm_logger.info(f"Rate Limit Info: {rate_limit_info}")
        
        # Clean the content if it's text format
        if response_format == "text" and content:
            if llm_logger:
                llm_logger.info("🤖 CLEANING TEXT CONTENT:")
                llm_logger.info(f"Before cleaning: {repr(content)}")
            
            # Remove any JSON-like structures
            content = content.strip()
            # Remove JSON wrapper if present
            if content.startswith('{"') and content.endswith('"}'):
                try:
                    import json
                    parsed = json.loads(content)
                    if isinstance(parsed, dict) and "paragraph" in parsed:
                        content = parsed["paragraph"]
                        if llm_logger:
                            llm_logger.info(f"Extracted from JSON: {repr(content)}")
                except:
                    if llm_logger:
                        llm_logger.info("Failed to parse JSON wrapper")
                    pass
            # Remove any remaining JSON artifacts
            content = re.sub(r'^\s*{[^}]*"paragraph":\s*"', '', content)
            content = re.sub(r'"\s*}\s*$', '', content)
            content = re.sub(r'{\s*"paragraph":\s*"([^"]*)"\s*}', r'\1', content)
            
            if llm_logger:
                llm_logger.info(f"After cleaning: {repr(content)}")
        
        if llm_logger:
            llm_logger.info("🤖 FINAL OUTPUT:")
            llm_logger.info(content)
            llm_logger.info(f"🤖 OUTPUT LENGTH: {len(content)} chars")
            llm_logger.info("🤖 LLM CALL END")
            llm_logger.info("=" * 80)
        
        return content, rate_limit_info
        
    except Exception as e:
        if llm_logger:
            llm_logger.error(f"❌ LLM API error: {e}")
            llm_logger.error(f"❌ Error type: {type(e).__name__}")
            llm_logger.error(f"❌ Full error details: {str(e)}")
            llm_logger.info("🤖 LLM CALL END (ERROR)")
            llm_logger.info("=" * 80)
        raise e

async def call_llm_async_with_retry(model: str, prompt: str, response_format: str = "json_object", max_retries: int = 3, llm_logger=None, schema_type: str = "content", pdf_data: Optional[bytes] = None, thinking_budget: Optional[int] = None, section_structure: dict = None):
    """Call LLM with dynamic rate limit adjustment
    
    Args:
        model: Model name
        prompt: The prompt to send
        response_format: "json_object" or "text"
        max_retries: Maximum number of retries
        llm_logger: Logger instance
        schema_type: "content", "structure", "classification", or "sanitization"
        pdf_data: Optional PDF data for multimodal models
        thinking_budget: Optional thinking budget for Gemini Flash models (0=off, 1-24576=on, -1=model decides)
    """
    global rate_limit_state
    
    for attempt in range(max_retries):
        try:
            # Check if we need to wait based on rate limits
            current_time = time.time()
            time_since_last = current_time - rate_limit_state["last_request_time"]
            
            if time_since_last < rate_limit_state["min_interval"]:
                wait_time = rate_limit_state["min_interval"] - time_since_last
                print(f"    ⏳ Rate limit: waiting {wait_time:.2f}s before next request")
                await asyncio.sleep(wait_time)
            
            loop = asyncio.get_event_loop()
            result, rate_limit_info = await loop.run_in_executor(
                None, call_llm_sync, model, prompt, response_format, llm_logger, schema_type, pdf_data, thinking_budget
            )
            
            # Update rate limit state
            rate_limit_state["last_request_time"] = time.time()
            
            # Update rate limit information if available
            if rate_limit_info["requests_remaining"] is not None:
                rate_limit_state["requests_remaining"] = int(rate_limit_info["requests_remaining"])
                print(f"    📊 Rate limit: {rate_limit_state['requests_remaining']} requests remaining")
                
                # Adjust minimum interval based on remaining requests
                if rate_limit_state["requests_remaining"] < 5:
                    rate_limit_state["min_interval"] = 2.0  # 2 seconds if running low
                elif rate_limit_state["requests_remaining"] < 10:
                    rate_limit_state["min_interval"] = 1.0  # 1 second if moderate
                else:
                    rate_limit_state["min_interval"] = 0.1  # 100ms if plenty remaining
            
            if rate_limit_info["reset_time"] is not None:
                rate_limit_state["reset_time"] = int(rate_limit_info["reset_time"])
            
            return result
            
        except Exception as e:
            error_msg = str(e).lower()
            print(f"    ❌ LLM call attempt {attempt + 1}/{max_retries} failed: {e}")
            
            if "timeout" in error_msg or "timed out" in error_msg:
                print(f"    ⏰ Timeout detected, attempt {attempt + 1}/{max_retries}")
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 2  # Exponential backoff: 2s, 4s, 6s
                    print(f"    ⏳ Waiting {wait_time}s before retry...")
                    await asyncio.sleep(wait_time)
                else:
                    print(f"    ❌ All {max_retries} attempts timed out")
                    raise e
            elif "rate_limit" in error_msg and attempt < max_retries - 1:
                # Extract wait time from error message if possible
                wait_time = 2.0  # Default wait time
                
                # Try to extract specific wait time from error
                if "retry after" in error_msg:
                    try:
                        # Look for patterns like "retry after X seconds"
                        import re
                        match = re.search(r'retry after (\d+)', error_msg)
                        if match:
                            wait_time = int(match.group(1))
                    except:
                        pass
                
                print(f"    ⚠️  Rate limit hit, waiting {wait_time}s (attempt {attempt + 1}/{max_retries})")
                await asyncio.sleep(wait_time)
                
                # Increase minimum interval after rate limit
                rate_limit_state["min_interval"] = min(rate_limit_state["min_interval"] * 1.5, 5.0)
            else:
                print(f"    ❌ Non-retryable error: {e}")
                raise e


async def ai_match_preference(preference_description: str, element: Dict, preference_context: Dict = None, llm_logger=None) -> Tuple[bool, float, str]:
    """Use AI to determine if an element matches a user preference
    
    Args:
        preference_description: Natural language description of what the user wants
        element: The document element to check (from DocumentProfile)
        preference_context: Additional context about the preference
        
    Returns:
        Tuple of (matches: bool, confidence: float, reasoning: str)
    """
    # Build a comprehensive description of the element
    element_description = []
    
    # Add type information
    if 'type' in element:
        element_description.append(f"Type: {element['type']}")
    
    # Add title/name information
    if 'title' in element:
        element_description.append(f"Title: {element['title']}")
    elif 'name' in element:
        element_description.append(f"Name: {element['name']}")
    
    # Add numbering if present
    if 'numbering' in element:
        element_description.append(f"Numbering: {element['numbering']}")
    
    # Add level/position information
    if 'level' in element:
        element_description.append(f"Level: {element['level']}")
    if 'position' in element:
        element_description.append(f"Position in document: {element['position']}")
    
    # Add domain/topic information
    if 'domain' in element:
        element_description.append(f"Domain: {element['domain']}")
    
    # Add confidence scores if present
    if 'confidence' in element:
        element_description.append(f"Confidence: {element['confidence']}")
    
    # Add any matched keywords
    if 'matched_keywords' in element:
        element_description.append(f"Keywords: {', '.join(element['matched_keywords'])}")
    
    # Add raw match if present
    if 'raw_match' in element:
        element_description.append(f"Raw text: {element['raw_match']}")
    
    element_desc_str = "\n".join(element_description)
    
    # Build the prompt
    prompt = f"""Analyze whether the following document element matches the user's preference.

User's Preference: {preference_description}

Document Element:
{element_desc_str}

Additional Context: {json.dumps(preference_context) if preference_context else "None"}

Determine:
1. Whether this element matches what the user is looking for
2. Your confidence level (0-1) in this determination
3. A brief explanation of your reasoning

Consider:
- The user's preference might be expressed in any language
- Structural references (like "third section" or "part 3") should match appropriately numbered elements
- Content type preferences should match based on the element's characteristics
- Be flexible with variations in naming (e.g., "Chapter 3" vs "Section 3" vs "Part III")
"""

    try:
        from config.settings import MODEL_CONFIG
        response = await call_llm_async_with_retry(
            model=MODEL_CONFIG.get("classification_tasks", "gpt-4o-mini"),
            prompt=prompt,
            response_format="json_object",
            llm_logger=llm_logger,
            schema_type="preference_matching"
        )
        
        result = json.loads(response) if isinstance(response, str) else response
        
        return (
            result.get('matches', False),
            result.get('confidence', 0.0),
            result.get('reasoning', 'No reasoning provided')
        )
        
    except Exception as e:
        print(f"❌ AI preference matching failed: {e}")
        # Fallback to basic matching
        return (False, 0.0, f"AI matching failed: {str(e)}")


async def parse_user_instructions_to_preferences(user_instructions: str, base_query: str, available_sources: list, available_doc_types: list, source_metadata: list = None, llm_logger=None) -> List['UserPreference']:
    """
    Parse user instructions into UserPreference objects using Query Rewriting approach.
    This integrates Query Rewriting with the generalized preference system.
    
    Args:
        user_instructions: Raw user instructions about their learning preferences  
        base_query: The main query/topic the user is asking about
        available_sources: List of available source filenames
        available_doc_types: List of available document types
        source_metadata: Optional metadata about sources
        
    Returns:
        List of UserPreference objects representing the user's constraints
    """
    if not user_instructions or not user_instructions.strip():
        # No constraints - return empty preferences list
        return []
    
    # Build context for the LLM
    source_context = ""
    if source_metadata:
        source_context = "\n\nAvailable Sources:\n"
        for meta in source_metadata[:10]:  # Limit for token efficiency
            filename = meta.get("filename", "Unknown")
            preview = meta.get("preview", "No preview available")[:200]
            char_count = meta.get("char_count", 0)
            page_count = meta.get("page_count", 0)
            doc_type = meta.get("document_type", "unknown")
            
            source_context += f"\n- {filename} ({doc_type}):\n"
            source_context += f"  Size: {char_count:,} characters, {page_count} pages\n"
            source_context += f"  Preview: {preview}...\n"
    
    # Create a prompt for preference extraction
    preference_extraction_prompt = f"""
You are an intelligent preference analyzer. Your task is to transform user instructions into structured UserPreference objects for a generalized document filtering system.

User Instructions: "{user_instructions}"
Base Query/Topic: "{base_query}"

Available Sources:
{json.dumps(available_sources, indent=2)}

Available Document Types:
{json.dumps(available_doc_types, indent=2)}
{source_context}

Transform the user's instructions into UserPreference objects. Focus on what the user wants to INCLUDE, EXCLUDE, PRIORITIZE, or DEPRIORITIZE.

Examples:
- "only Jeffrey W's textbook" → preference_type: "source", target_values: ["Jeffrey_W"], action: "include"
- "chapters 1, 2, 3" → preference_type: "structure", target_values: ["chapter 1", "chapter 2", "chapter 3"], action: "include"  
- "mathematical formulas" → preference_type: "content_type", target_values: ["mathematical"], action: "prioritize"
- "avoid advanced topics" → preference_type: "difficulty", target_values: ["advanced"], action: "exclude"

Available preference types: source, structure, content_type, topic, difficulty, document_type, author
Available match strategies: semantic, ai_classification
Available actions: include, exclude, prioritize, deprioritize

Return a JSON array of UserPreference objects with this structure:
[
  {{
    "preference_type": "source|structure|content_type|topic|difficulty|document_type|author",
    "match_strategy": "semantic|ai_classification",
    "target_values": ["value1", "value2"],
    "action": "include|exclude|prioritize|deprioritize", 
    "weight": 0.5-1.0,
    "context": {{}}
  }}
]
"""
    
    try:
        # Use GPT-4.1-mini for better efficiency and instruction following
        from config.settings import MODEL_CONFIG
        result_json = await call_llm_async_with_retry(
            model=MODEL_CONFIG.get("content_fallback_2", "gpt-4o-mini"),  # GPT-4.1-mini
            prompt=preference_extraction_prompt,
            response_format="json_object",
            max_retries=2,
            llm_logger=llm_logger,
            schema_type="generalized_preferences"
        )
        
        # Parse and validate result
        result = json.loads(result_json)
        preferences_data = result.get("preferences", [])
        
        if not preferences_data:
            # No preferences extracted
            return []
        
        # Convert JSON data to UserPreference objects
        user_preferences = []
        for pref_data in preferences_data:
            try:
                preference = UserPreference(
                    preference_type=pref_data.get("preference_type", "topic"),
                    match_strategy=MatchStrategy(pref_data.get("match_strategy", "semantic")),
                    target_values=pref_data.get("target_values", []),
                    action=PreferenceAction(pref_data.get("action", "include")),
                    weight=float(pref_data.get("weight", 0.8)),
                    context=pref_data.get("context", {})
                )
                user_preferences.append(preference)
            except (ValueError, KeyError) as e:
                print(f"[warn] Skipping invalid preference: {pref_data} - {e}")
                continue
                
        return user_preferences
        
    except Exception as e:
        print(f"[warn] Failed to parse instructions into preferences: {e}")
        # Return empty list on failure
        return []



async def analyze_user_preferences_generalized(user_instructions: str, available_sources: list, available_doc_types: list, document_text: str = "", source_metadata: list = None, llm_logger=None) -> List[UserPreference]:
    """
    Use generalized preference system to parse user instructions into structured preferences.
    Completely replaces the legacy preference system with flexible, extensible approach.
    
    Args:
        user_instructions: Raw user instructions about their learning preferences
        available_sources: List of available source filenames
        available_doc_types: List of available document types
        document_text: Full document text for context-aware parsing
        source_metadata: Optional metadata about sources
        
    Returns:
        List of UserPreference objects representing parsed preferences
    """
    if not user_instructions or not user_instructions.strip():
        return []
    
    try:
        from services.generalized_preferences import parse_natural_language_preferences, UserPreference, MatchStrategy, PreferenceAction
        
        logging.info(f"🔍 Analyzing user preferences with generalized system: '{user_instructions}'")
        
        # Use context-aware parsing with document text for better understanding
        preferences = parse_natural_language_preferences(user_instructions, 
                                                       # Create a mock document profile for context
                                                       type('MockProfile', (), {
                                                           'structural_elements': [],
                                                           'content_types': [],
                                                           'topics': [],
                                                           'difficulty_indicators': []
                                                       })())
        
        # Enhance with LLM-powered structured analysis for complex cases
        if len(preferences) == 0 or any('advanced' in instruction.lower() or 'specific' in instruction.lower() 
                                       for instruction in [user_instructions]):
            # Use LLM function calling for complex preference extraction
            enhanced_preferences = await _extract_preferences_with_llm(
                user_instructions, available_sources, available_doc_types, document_text, llm_logger
            )
            preferences.extend(enhanced_preferences)
        
        logging.info(f"📋 Extracted {len(preferences)} generalized preferences")
        for pref in preferences:
            logging.info(f"   - {pref.preference_type} ({pref.action.value}): {pref.target_values} (weight: {pref.weight})")
        
        return preferences
        
    except Exception as e:
        logging.error(f"Failed to analyze preferences with generalized system: {e}")
        return []


async def _extract_preferences_with_llm(user_instructions: str, available_sources: list, 
                                       available_doc_types: list, document_text: str, llm_logger=None) -> List[UserPreference]:
    """
    Use LLM with function calling to extract complex preferences that can't be parsed with simple rules.
    Uses structured schema to ensure reliable preference extraction.
    """
    from services.generalized_preferences import UserPreference, MatchStrategy, PreferenceAction
    
    # Define the function schema for structured preference extraction
    preference_schema = {
        "name": "extract_user_preferences",
        "description": "Extract structured user preferences from natural language instructions",
        "parameters": {
            "type": "object",
            "properties": {
                "preferences": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "preference_type": {
                                "type": "string",
                                "enum": ["section", "content_type", "difficulty", "topic", "source", "document_type", "author", "recency", "writing_style"],
                                "description": "Type of preference being expressed"
                            },
                            "match_strategy": {
                                "type": "string", 
                                "enum": ["ai_classification", "semantic"],
                                "description": "How to match this preference against content"
                            },
                            "target_values": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Specific values to match (e.g., ['Chapter 1', '6.1'] for sections)"
                            },
                            "action": {
                                "type": "string",
                                "enum": ["include", "exclude", "prioritize", "deprioritize"],
                                "description": "How to apply this preference"
                            },
                            "weight": {
                                "type": "number",
                                "minimum": 0.0,
                                "maximum": 1.0,
                                "description": "Strength of this preference (0.0-1.0)"
                            },
                            "reasoning": {
                                "type": "string",
                                "description": "Explanation of why this preference was extracted"
                            }
                        },
                        "required": ["preference_type", "match_strategy", "target_values", "action", "weight", "reasoning"],
                    }
                }
            },
            "required": ["preferences"],
        }
    }
    
    # Build context-rich prompt
    prompt = f"""Analyze the following user instructions and extract structured preferences.

User Instructions: "{user_instructions}"

Available Sources: {available_sources[:10]}  # Limit for token efficiency
Available Document Types: {available_doc_types}

Context: The user is working with academic/educational content and wants to customize their learning experience.

Extract ALL preferences expressed in the user instructions, including:
- Section/chapter preferences (e.g., "Chapter 1", "6.1", "Introduction")  
- Content type preferences (e.g., "mathematical", "examples", "definitions")
- Difficulty preferences (e.g., "advanced", "basic", "intermediate")
- Topic preferences (e.g., specific subjects or themes)
- Source preferences (specific files or authors)
- Any other learning preferences

For each preference:
1. Identify the specific type and values
2. Choose appropriate matching strategy (semantic for concepts, exact for specific names)
3. Determine the action (include/exclude/prioritize/deprioritize)
4. Set appropriate weight based on emphasis in user's language
5. Provide clear reasoning

Be precise - if user says "Chapter 1, 2, and 6.1", extract exactly those values, not "all chapters".
If user says "mathematical formulas", use "mathematical" as content_type with semantic matching.
"""
    
    try:
        response = call_llm_sync(
            model="gpt-4.1-mini",  # Use most capable model for complex parsing
            prompt=prompt,
            response_format="json_object",
            llm_logger=llm_logger,
            schema_type="generalized_preferences"  # New schema type
        )
        
        # Parse the structured response
        result = json.loads(response) if isinstance(response, str) else response
        preferences_data = result.get("preferences", [])
        
        # Convert to UserPreference objects
        preferences = []
        for pref_data in preferences_data:
            try:
                preference = UserPreference(
                    preference_type=pref_data["preference_type"],
                    match_strategy=MatchStrategy(pref_data["match_strategy"]),
                    target_values=pref_data["target_values"],
                    action=PreferenceAction(pref_data["action"]),
                    weight=float(pref_data["weight"]),
                    context={"reasoning": pref_data.get("reasoning", "")}
                )
                preferences.append(preference)
                logging.info(f"   🎯 LLM extracted: {preference.preference_type} -> {preference.target_values}")
                
            except Exception as e:
                logging.warning(f"Failed to create UserPreference from LLM output: {e}")
                continue
        
        return preferences
        
    except Exception as e:
        logging.error(f"LLM preference extraction failed: {e}")
        return []

    
