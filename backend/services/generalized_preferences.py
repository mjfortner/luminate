"""
Generalized Document Intelligence with Flexible User Preferences
Replaces hardcoded preference types with a flexible, extensible system.
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from enum import Enum
import re
from abc import ABC, abstractmethod

class MatchStrategy(Enum):
    EXACT = "exact"
    FUZZY = "fuzzy"
    SEMANTIC = "semantic" 
    AI_CLASSIFICATION = "ai_classification"

class PreferenceAction(Enum):
    INCLUDE = "include"
    EXCLUDE = "exclude"
    PRIORITIZE = "prioritize"
    DEPRIORITIZE = "deprioritize"

@dataclass
class UserPreference:
    """Flexible preference that can match any document attribute"""
    preference_type: str        # "section", "content_type", "difficulty", "topic", etc.
    match_strategy: MatchStrategy
    target_values: List[str]    # What to match against
    action: PreferenceAction    # How to apply the preference
    weight: float              # Strength of preference (0.0-1.0)
    context: Optional[Dict] = None  # Additional matching parameters

@dataclass 
class DocumentProfile:
    """Comprehensive profile of document attributes"""
    structural_elements: List[Dict]  # Chapters, sections, subsections
    content_types: List[Dict]        # Math, text, figures, tables, etc.
    topics: List[Dict]               # Extracted topics and themes
    difficulty_indicators: List[Dict] # Complexity assessments
    learning_approaches: List[Dict]  # Learning approach classifications (understanding, memorization, etc.)
    metadata: Dict                   # Author, date, source, etc.
    custom_attributes: Dict          # Domain-specific attributes
    # Note: content chunks are stored in vector database, not here

class BaseAnalyzer(ABC):
    """Base class for document analyzers"""
    
    @abstractmethod
    def analyze(self, text: str, context: Dict = None) -> List[Dict]:
        """Extract specific attributes from document"""
        pass

class StructuralAnalyzer(BaseAnalyzer):
    """Extracts document structure (chapters, sections, etc.)"""
    
    def analyze(self, text: str, context: Dict = None) -> List[Dict]:
        # Enhanced structure detection
        elements = []
        
        # Detect hierarchical structure with granular levels
        patterns = {
            'chapter': r'(?i)chapter\s+(\d+(?:\.\d+)*)[:\s](.+?)(?=\n)',
            'section': r'(?i)(?:^|\n)(\d+(?:\.\d+)+)[:\s\.](.+?)(?=\n)',
            'subsection': r'(?i)(?:^|\n)(\d+\.\d+\.\d+)[:\s\.](.+?)(?=\n)',
            'heading': r'(?i)(?:^|\n)(#{1,6})\s*(.+?)(?=\n)',
        }
        
        for element_type, pattern in patterns.items():
            matches = re.finditer(pattern, text)
            for match in matches:
                if element_type == 'heading':
                    level = len(match.group(1))
                    title = match.group(2).strip()
                    numbering = ""
                else:
                    numbering = match.group(1) if match.group(1) else ""
                    title = match.group(2).strip()
                    level = len(numbering.split('.'))
                
                elements.append({
                    'type': element_type,
                    'title': title,
                    'numbering': numbering,
                    'level': level,
                    'position': match.start(),
                    'raw_match': match.group(0)
                })
        
        return sorted(elements, key=lambda x: x['position'])



class LearningApproachAnalyzer(BaseAnalyzer):
    """Classifies content by learning approach using semantic embeddings"""
    
    # Class-level cache for approach embeddings (computed once and reused)
    _approach_embeddings = {}
    _embeddings_computed = False
    
    def __init__(self):
        # Standard learning approach categories
        self.approach_categories = [
            'understanding', 'memorization', 'application', 'analysis', 'mixed'
        ]
        
        # Initialize embeddings on first use
        self._ensure_embeddings_computed()
    
    def _ensure_embeddings_computed(self):
        """Compute approach embeddings once at class level"""
        if LearningApproachAnalyzer._embeddings_computed:
            return
            
        try:
            # Use lazy import to avoid circular dependency
            import importlib
            vector_service = importlib.import_module('services.vector_service')
            embedding_model = vector_service.embedding_model
            
            # Compute all approach embeddings once
            embeddings = embedding_model.encode(self.approach_categories)
            
            # Store in class-level cache
            for approach, embedding in zip(self.approach_categories, embeddings):
                LearningApproachAnalyzer._approach_embeddings[approach.lower()] = embedding
            
            LearningApproachAnalyzer._embeddings_computed = True
            
        except Exception as e:
            print(f"   ⚠️ Failed to compute approach embeddings: {e}")
    
    def _get_semantic_similarity(self, text_excerpt: str, approach_type: str) -> float:
        """Calculate semantic similarity between text and learning approach"""
        try:
            # Use lazy import to avoid circular dependency
            import importlib
            import numpy as np
            
            vector_service = importlib.import_module('services.vector_service')
            embedding_model = vector_service.embedding_model
            
            approach_key = approach_type.lower().strip()
            if approach_key not in LearningApproachAnalyzer._approach_embeddings:
                return 0.0
            
            # Get text embedding (only compute this once per text)
            text_embedding = embedding_model.encode([text_excerpt])[0]
            approach_embedding = LearningApproachAnalyzer._approach_embeddings[approach_key]
            
            # Calculate cosine similarity
            similarity = np.dot(text_embedding, approach_embedding) / (
                np.linalg.norm(text_embedding) * np.linalg.norm(approach_embedding)
            )
            
            return max(0.0, float(similarity))
            
        except Exception as e:
            print(f"   ⚠️ Failed to calculate approach similarity: {e}")
            return 0.0
    
    def analyze(self, text: str, context: Dict = None) -> List[Dict]:
        """Analyze learning approaches using semantic similarity"""
        
        # Split text into manageable chunks for analysis
        text_chunks = [text[i:i+500] for i in range(0, len(text), 400)]  # Overlapping chunks
        
        approach_scores = {}
        
        for approach in self.approach_categories:
            total_similarity = 0.0
            chunk_count = 0
            
            for chunk in text_chunks[:5]:  # Limit to first 5 chunks for performance
                if len(chunk.strip()) > 50:  # Only analyze substantial chunks
                    similarity = self._get_semantic_similarity(chunk, approach)
                    total_similarity += similarity
                    chunk_count += 1
            
            # Average similarity across chunks
            avg_similarity = total_similarity / max(1, chunk_count)
            approach_scores[approach] = avg_similarity
        
        # Find the best matching approach
        if approach_scores:
            best_approach = max(approach_scores.keys(), key=lambda k: approach_scores[k])
            confidence = approach_scores[best_approach]
            
            # Only return high-confidence classifications
            if confidence > 0.3:
                return [{
                    'approach': best_approach,
                    'confidence': confidence,
                    'scores': approach_scores
                }]
        
        # Return mixed approach as default for low-confidence cases
        return [{
            'approach': 'mixed',
            'confidence': 0.5,
            'scores': approach_scores
        }]

class GeneralizedDocumentAnalyzer:
    """Main analyzer that coordinates all analysis types with LLM-enhanced probabilistic analysis"""
    
    def __init__(self):
        self.analyzers = {
            'structure': StructuralAnalyzer(),
            'learning_approach': LearningApproachAnalyzer(),
        }
    
    def add_analyzer(self, name: str, analyzer: BaseAnalyzer):
        """Add custom analyzer for domain-specific needs"""
        self.analyzers[name] = analyzer
    
    async def analyze_document(self, text: str, context: Dict = None, user_preferences: List[UserPreference] = None, structural_map: Dict = None) -> DocumentProfile:
        """
        Perform comprehensive document analysis with LLM-enhanced probabilistic analysis
        When user preferences are provided, the analysis is tailored to extract metadata relevant to those preferences
        """
        print(f"🔍 Performing generalized document analysis...")
        
        # Initialize metadata with structural mapping results if available
        initial_metadata = {}
        if structural_map:
            doc_type = structural_map.get('document_type', 'unknown')
            print(f"   🔍 DEBUG: analyze_document received structural_map with document_type: '{doc_type}'")
            
            initial_metadata.update({
                'type': doc_type,
                'structural_analysis_completed': True,
                'total_structural_elements': structural_map.get('total_elements', 0)
            })
            # Add any additional metadata from structural mapping
            if 'document_metadata' in structural_map:
                initial_metadata.update(structural_map['document_metadata'])
                print(f"   🔍 DEBUG: Added document_metadata: {structural_map['document_metadata']}")
        else:
            print(f"   🔍 DEBUG: analyze_document called without structural_map")
        
        print(f"   🔍 DEBUG: Final initial_metadata: {initial_metadata}")
        
        profile = DocumentProfile(
            structural_elements=[],
            content_types=[],
            topics=[],
            difficulty_indicators=[],
            learning_approaches=[],
            metadata=initial_metadata,
            custom_attributes={}
        )
        
        # Phase 1: Run base analyzers (fast, rule-based)
        for analyzer_name, analyzer in self.analyzers.items():
            try:
                results = analyzer.analyze(text, context)
                
                if analyzer_name == 'structure':
                    profile.structural_elements = results
                elif analyzer_name == 'learning_approach':
                    profile.learning_approaches = results
                else:
                    # Custom analyzer
                    profile.custom_attributes[analyzer_name] = results
                    
                print(f"   ✅ {analyzer_name}: {len(results)} elements found")
                
            except Exception as e:
                print(f"   ❌ {analyzer_name}: Analysis failed - {e}")
        
        # Phase 2: LLM-enhanced probabilistic analysis based on user preferences
        if user_preferences:
            try:
                enhanced_profile = await self._enhance_with_llm_analysis(text, profile, user_preferences)
                if enhanced_profile:
                    profile = enhanced_profile
                    print(f"   🤖 LLM enhancement completed based on {len(user_preferences)} user preferences")
            except Exception as e:
                print(f"   ⚠️ LLM enhancement failed, using base analysis: {e}")
        
        # Note: content_chunks are not created here - they come from vector database chunks
        # The chunked content should be retrieved via vector similarity search, not re-chunked
        
        return profile
    
    async def _enhance_with_llm_analysis(self, text: str, base_profile: DocumentProfile, user_preferences: List[UserPreference]) -> DocumentProfile:
        """
        Use LLM to enhance document analysis based on user preferences
        This makes the metadata extraction probabilistic and preference-aware
        """
        try:
            from services.llm_service import call_llm_async_with_retry
            from config.settings import MODEL_CONFIG
            import json
            
            # Group preferences by type for targeted analysis
            preference_groups = {}
            for pref in user_preferences:
                pref_type = pref.preference_type
                if pref_type not in preference_groups:
                    preference_groups[pref_type] = []
                preference_groups[pref_type].append({
                    'targets': pref.target_values,
                    'action': pref.action.value,
                    'weight': pref.weight
                })
            
            # Create targeted analysis prompt
            analysis_prompt = f"""
You are an expert document analyzer. Analyze this document to extract metadata that is specifically relevant to the user's learning preferences.

DOCUMENT TEXT (first 2000 chars):
{text[:2000]}...

USER PREFERENCES TO FOCUS ON:
{json.dumps(preference_groups, indent=2)}

TARGETED ANALYSIS INSTRUCTIONS:
Based on the user's preferences, perform probabilistic analysis to extract:

1. STRUCTURAL ELEMENTS: If user has structural preferences (chapter, section, etc.), identify ALL structural elements with high accuracy
2. CONTENT TYPES: If user has content type preferences, classify content with confidence scores
3. TOPICS: If user has topic preferences, extract domain-specific topics and themes
4. DIFFICULTY LEVELS: If user has difficulty preferences, assess complexity levels
5. CUSTOM ATTRIBUTES: Extract any other attributes relevant to the user's specific preferences

For each element found, provide:
- element_type: The type of element (structure/content_type/topic/difficulty/custom)
- category: Specific category within that type
- value: The actual value or description
- confidence: Probability score (0.0-1.0) of accuracy
- relevance_to_preferences: How well this matches user preferences (0.0-1.0)
- position_estimate: Approximate position in document (0.0-1.0)

CRITICAL: Focus your analysis on elements that are most relevant to the user's stated preferences. This is probabilistic analysis - provide confidence scores for everything.

Return a JSON object with arrays for each element type.
"""
            
            # Use appropriate model for document analysis
            model = MODEL_CONFIG.get("document_analysis", "gemini-2.5-flash")
            
            response = await call_llm_async_with_retry(
                model=model,
                prompt=analysis_prompt,
                response_format="json_object",
                max_retries=2,
                schema_type="document_analysis_enhanced"
            )
            
            # Parse and integrate results
            llm_results = json.loads(response)
            
            # Enhance base profile with LLM results
            enhanced_profile = base_profile
            
            # Process structural elements
            if 'structural_elements' in llm_results:
                enhanced_structural = []
                for elem in llm_results['structural_elements']:
                    enhanced_elem = {
                        'type': elem.get('category', 'unknown'),
                        'title': elem.get('value', ''),
                        'confidence': float(elem.get('confidence', 0.5)),
                        'relevance_to_preferences': float(elem.get('relevance_to_preferences', 0.5)),
                        'position': float(elem.get('position_estimate', 0.0)),
                        'source': 'llm_enhanced'
                    }
                    enhanced_structural.append(enhanced_elem)
                
                # Merge with base structural elements
                enhanced_profile.structural_elements.extend(enhanced_structural)
            
            # Process content types
            if 'content_types' in llm_results:
                enhanced_content_types = []
                for elem in llm_results['content_types']:
                    enhanced_ct = {
                        'type': elem.get('category', 'general'),
                        'confidence': float(elem.get('confidence', 0.5)),
                        'relevance_to_preferences': float(elem.get('relevance_to_preferences', 0.5)),
                        'description': elem.get('value', ''),
                        'source': 'llm_enhanced'
                    }
                    enhanced_content_types.append(enhanced_ct)
                
                # Merge with base content types
                enhanced_profile.content_types.extend(enhanced_content_types)
            
            # Process topics
            if 'topics' in llm_results:
                enhanced_topics = []
                for elem in llm_results['topics']:
                    enhanced_topic = {
                        'domain': elem.get('category', 'general'),
                        'description': elem.get('value', ''),
                        'confidence': float(elem.get('confidence', 0.5)),
                        'relevance_to_preferences': float(elem.get('relevance_to_preferences', 0.5)),
                        'source': 'llm_enhanced'
                    }
                    enhanced_topics.append(enhanced_topic)
                
                # Merge with base topics
                enhanced_profile.topics.extend(enhanced_topics)
            
            # Process difficulty indicators
            if 'difficulty_levels' in llm_results:
                enhanced_difficulty = []
                for elem in llm_results['difficulty_levels']:
                    enhanced_diff = {
                        'level': elem.get('category', 'intermediate'),
                        'confidence': float(elem.get('confidence', 0.5)),
                        'relevance_to_preferences': float(elem.get('relevance_to_preferences', 0.5)),
                        'reasoning': elem.get('value', ''),
                        'source': 'llm_enhanced'
                    }
                    enhanced_difficulty.append(enhanced_diff)
                
                # Merge with base difficulty indicators
                enhanced_profile.difficulty_indicators.extend(enhanced_difficulty)
            
            # Process learning approaches
            if 'learning_approaches' in llm_results:
                enhanced_learning_approaches = []
                for elem in llm_results['learning_approaches']:
                    enhanced_la = {
                        'approach': elem.get('category', 'mixed'),
                        'confidence': float(elem.get('confidence', 0.5)),
                        'relevance_to_preferences': float(elem.get('relevance_to_preferences', 0.5)),
                        'description': elem.get('value', ''),
                        'source': 'llm_enhanced'
                    }
                    enhanced_learning_approaches.append(enhanced_la)
                
                # Merge with base learning approaches
                enhanced_profile.learning_approaches.extend(enhanced_learning_approaches)
            
            # Process custom attributes
            if 'custom_attributes' in llm_results:
                for custom_elem in llm_results['custom_attributes']:
                    attr_type = custom_elem.get('category', 'custom')
                    if attr_type not in enhanced_profile.custom_attributes:
                        enhanced_profile.custom_attributes[attr_type] = []
                    
                    enhanced_profile.custom_attributes[attr_type].append({
                        'value': custom_elem.get('value', ''),
                        'confidence': float(custom_elem.get('confidence', 0.5)),
                        'relevance_to_preferences': float(custom_elem.get('relevance_to_preferences', 0.5)),
                        'source': 'llm_enhanced'
                    })
            
            # Add metadata about the enhancement
            enhanced_profile.metadata.update({
                'llm_enhanced': True,
                'enhancement_based_on_preferences': len(user_preferences),
                'preference_types_considered': list(preference_groups.keys())
            })
            
            return enhanced_profile
            
        except Exception as e:
            print(f"   ❌ LLM enhancement failed: {e}")
            return base_profile

class PreferenceMatcher:
    """Matches user preferences against document profiles"""
    
    def __init__(self):
        self.matching_strategies = {
            MatchStrategy.EXACT: self._exact_match,
            MatchStrategy.FUZZY: self._fuzzy_match,
            MatchStrategy.SEMANTIC: self._semantic_match,
            MatchStrategy.AI_CLASSIFICATION: self._ai_classification_match,
        }
        # Dynamic caching for document type embeddings - populated on-demand
        self._document_type_embeddings = {}
        self._pending_document_types = set()  # Types that need embeddings computed
    
    def _register_document_type(self, doc_type: str):
        """Register a document type for embedding computation if not already cached."""
        doc_type_lower = doc_type.lower().strip()
        if doc_type_lower and doc_type_lower not in self._document_type_embeddings:
            self._pending_document_types.add(doc_type_lower)
    
    def _compute_pending_embeddings(self):
        """Compute embeddings for all pending document types in batch."""
        if not self._pending_document_types:
            return
            
        pending_list = list(self._pending_document_types)
        print(f"   📚 Computing embeddings for {len(pending_list)} document types: {pending_list}")
        
        try:
            # Use lazy import to avoid circular dependency
            import importlib
            vector_service = importlib.import_module('services.vector_service')
            embedding_model = vector_service.embedding_model
            embeddings = embedding_model.encode(pending_list)
            
            for i, doc_type in enumerate(pending_list):
                if i < len(embeddings):
                    self._document_type_embeddings[doc_type] = embeddings[i]
            
            print(f"   ✅ Cached embeddings for {len(pending_list)} document types")
            self._pending_document_types.clear()
            
        except Exception as e:
            print(f"   ⚠️ Failed to compute document type embeddings: {e}")
    
    def _get_semantic_similarity(self, text1: str, text2: str) -> float:
        """Calculate cosine similarity between document types using cached embeddings."""
        text1_lower = text1.lower().strip()
        text2_lower = text2.lower().strip()
        
        # Register both types for embedding if not cached
        self._register_document_type(text1_lower)
        self._register_document_type(text2_lower)
        
        # Compute any pending embeddings
        self._compute_pending_embeddings()
        
        # Get embeddings from cache
        emb1 = self._document_type_embeddings.get(text1_lower)
        emb2 = self._document_type_embeddings.get(text2_lower)
        
        if emb1 is None or emb2 is None:
            print(f"   ⚠️ Missing embeddings for semantic similarity: '{text1}' vs '{text2}'")
            return 0.0
        
        try:
            import numpy as np
            dot_product = np.dot(emb1, emb2)
            norm1 = np.linalg.norm(emb1)
            norm2 = np.linalg.norm(emb2)
            
            if norm1 == 0 or norm2 == 0:
                return 0.0
                
            similarity = dot_product / (norm1 * norm2)
            return max(0.0, similarity)  # Ensure non-negative
            
        except Exception as e:
            print(f"   ⚠️ Semantic similarity calculation failed: {e}")
            return 0.0
    
    def _exact_match(self, target: str, element: Dict, context: Dict = None) -> float:
        """
        Fast exact string matching - case insensitive
        Perfect for document_type, source, and other categorical preferences
        """
        # Extract text to match against from element
        element_texts = []
        
        # Add various element fields that might contain the target
        if element.get('title'):
            element_texts.append(element['title'])
        if element.get('type'):
            element_texts.append(element['type'])
        if element.get('domain'):
            element_texts.append(element['domain'])
        if element.get('level'):
            element_texts.append(str(element['level']))
            
        # Normalize target for comparison
        target_lower = target.lower().strip()
        
        # Check for exact matches (case insensitive)
        for text in element_texts:
            text_lower = str(text).lower().strip()
            
            # Exact match
            if target_lower == text_lower:
                return 1.0
                
            # Target is contained in element text
            if target_lower in text_lower:
                return 0.8
                
            # Element text is contained in target (for cases like "lecture_slides" matching "slides")
            if text_lower in target_lower:
                return 0.7
        
        return 0.0
    
    def _fuzzy_match(self, target: str, element: Dict, context: Dict = None) -> float:
        """
        Fast fuzzy string matching using word overlap
        Good for structural elements, difficulty levels, and partial matches
        """
        # Extract text to match against from element
        element_texts = []
        
        if element.get('title'):
            element_texts.append(element['title'])
        if element.get('type'):
            element_texts.append(element['type'])
        if element.get('domain'):
            element_texts.append(element['domain'])
        if element.get('level'):
            element_texts.append(str(element['level']))
        if element.get('description'):
            element_texts.append(element['description'])
            
        # Normalize target
        target_words = set(target.lower().split())
        
        best_score = 0.0
        
        for text in element_texts:
            if not text:
                continue
                
            text_lower = str(text).lower()
            text_words = set(text_lower.split())
            
            # Calculate word overlap ratio
            if text_words:
                overlap = len(target_words.intersection(text_words))
                union = len(target_words.union(text_words))
                
                # Jaccard similarity
                jaccard_score = overlap / union if union > 0 else 0.0
                
                # Also check substring matches for compound words
                substring_score = 0.0
                for target_word in target_words:
                    for text_word in text_words:
                        if target_word in text_word or text_word in target_word:
                            substring_score += 0.5
                
                # Combine scores
                combined_score = max(jaccard_score, min(substring_score / len(target_words), 1.0))
                best_score = max(best_score, combined_score)
        
        return best_score
    
    async def _filter_meaningful_elements(self, elements: List[Dict]) -> List[Dict]:
        """Filter elements for semantic meaningfulness - DISABLED FOR PERFORMANCE"""
        if not elements:
            return []
        
        # CRITICAL OPTIMIZATION: Skip AI filtering entirely to prevent timeouts
        # Use aggressive heuristic filtering only
        candidates = []
        for element in elements[:15]:  # Hard limit to first 15 elements
            title = element.get('title', '').strip()
            if (title and len(title) > 2 and len(title) < 100 and 
                len(title.split()) > 0 and  # Has words
                not title.isdigit()):  # Not just numbers
                candidates.append(element)
        
        print(f"   🚀 PERFORMANCE: Skipped AI filtering, using top {len(candidates)} elements")
        return candidates[:10]  # Return maximum 10 elements

    async def _batch_generate_embeddings(self, preferences: List[UserPreference], 
                                       elements: List[Dict]) -> Dict[str, List[float]]:
        """Generate all embeddings in batches to minimize API calls - EXTREME OPTIMIZATION"""
        try:
            # Use lazy import to avoid circular dependency
            import importlib
            vector_service = importlib.import_module('services.vector_service')
            generate_embeddings = vector_service.generate_embeddings
            
            # CRITICAL FIX: Limit total operations to prevent timeout cascade
            MAX_TOTAL_TEXTS = 25  # Extreme limit to prevent API overload
            
            # Collect unique texts with aggressive deduplication
            text_set = set()
            
            # Add preference targets (highest priority)
            for pref in preferences:
                for target in pref.target_values:
                    if target and isinstance(target, str) and len(target.strip()) > 0:
                        text_set.add(target.strip())
            
            # Add element texts WITHOUT calling LLM (use simple field extraction)
            element_count = 0
            for element in elements:
                if element_count >= 10:  # Hard limit on element processing
                    break
                    
                # Use direct field access instead of LLM extraction
                for field in ['title', 'description', 'type']:
                    text = element.get(field, '')
                    if text and isinstance(text, str) and len(text.strip()) > 2:
                        clean_text = text.strip()[:50]  # Truncate to prevent long embeddings
                        text_set.add(clean_text)
                        if len(text_set) >= MAX_TOTAL_TEXTS:
                            break
                
                element_count += 1
                if len(text_set) >= MAX_TOTAL_TEXTS:
                    break
            
            texts_to_embed = list(text_set)[:MAX_TOTAL_TEXTS]
            
            if not texts_to_embed:
                return {}
            
            print(f"   📦 EXTREME OPTIMIZATION: Batch embedding {len(texts_to_embed)} texts (max {MAX_TOTAL_TEXTS})")
            embeddings = await generate_embeddings(texts_to_embed)
            
            # Create cache with consistent key mapping
            embedding_cache = {}
            for i, text in enumerate(texts_to_embed):
                if i < len(embeddings):
                    # Use consistent key format: strip whitespace and limit length
                    cache_key = f"text_{str(text).strip()[:50]}"
                    embedding_cache[cache_key] = embeddings[i]
            
            return embedding_cache
            
        except Exception as e:
            print(f"   ❌ Batch embedding failed: {e}")
            return {}

    async def apply_preferences(self, document_profile: DocumentProfile, 
                         preferences: List[UserPreference],
                         structural_context: Dict[str, Dict] = None,
                         llm_logger=None,
                         source_text: str = None) -> Dict[str, Any]:
        """Apply all preferences with batched embeddings for efficiency"""
        
        results = {
            'matches': [],
            'scores': {},
            'explanations': [],
            'structural_matches': []
        }
        
        # Pre-filter and batch embed for semantic preferences
        semantic_preferences = [p for p in preferences if p.match_strategy == MatchStrategy.SEMANTIC]
        
        if semantic_preferences:
            # Collect all elements from all preference types
            all_elements = []
            for pref in semantic_preferences:
                elements = await self._get_elements_by_type(document_profile, pref.preference_type, pref.target_values, llm_logger, source_text)
                all_elements.extend(elements)
            
            # Remove duplicates and filter for meaningfulness
            unique_elements = {elem.get('title', ''): elem for elem in all_elements}.values()
            meaningful_elements = await self._filter_meaningful_elements(list(unique_elements))
            
            # Batch generate all embeddings
            self._embedding_cache = await self._batch_generate_embeddings(semantic_preferences, meaningful_elements)
        
        for preference in preferences:
            match_result = await self._apply_single_preference(document_profile, preference, llm_logger, source_text)
            
            # Enhanced: Also check structural context if available
            if structural_context:
                context_match = await self._match_against_structural_context(
                    preference, structural_context
                )
                
                # Use best match (document analysis vs structural context)
                if context_match['score'] > match_result['score']:
                    match_result = context_match
                    match_result['source'] = 'structural_context'
                    results['structural_matches'].append(match_result)
                else:
                    match_result['source'] = 'document_analysis'
            
            results['matches'].append(match_result)
            
            # Aggregate scores
            if match_result['score'] > 0:
                pref_type = preference.preference_type
                if pref_type not in results['scores']:
                    results['scores'][pref_type] = 0
                results['scores'][pref_type] += match_result['score'] * preference.weight
            
            results['explanations'].append(match_result['explanation'])
        
        return results
    
    async def _match_against_structural_context(self, preference: UserPreference, 
                                        structural_context: Dict[str, Dict]) -> Dict[str, Any]:
        """Match preference against structural context information (fully generalizable)"""
        
        best_score = 0.0
        best_match = None
        
        for target_value in preference.target_values:
            for context_type, context_data in structural_context.items():
                # Create element structure for matching
                element = {
                    'type': context_type,
                    'title': context_data.get('title', ''),
                    'numbering': context_data.get('numbering', ''),
                    'level': context_data.get('level', 1),
                    'element_id': context_data.get('element_id', ''),
                    'confidence': context_data.get('confidence', 1.0)
                }
                
                # Apply matching strategy (AI classification handles generalizability)
                matcher = self.matching_strategies.get(preference.match_strategy)
                if matcher:
                    if preference.match_strategy == MatchStrategy.SEMANTIC:
                        score = await matcher(target_value, element, preference.context or {})
                    else:
                        score = matcher(target_value, element, preference.context or {})
                    
                    if score > best_score:
                        best_score = score
                        best_match = {
                            'element': element,
                            'target': target_value,
                            'score': score,
                            'context_type': context_type
                        }
        
        if best_match:
            explanation = f"Structural context: '{best_match['target']}' matched {best_match['context_type']}('{best_match['element']['title']}') with score {best_score:.2f}"
        else:
            explanation = f"No structural context match found for '{preference.target_values}'"
        
        return {
            'score': best_score,
            'matches': [best_match] if best_match else [],
            'explanation': explanation,
            'preference': preference
        }
    
    async def _apply_single_preference(self, profile: DocumentProfile, 
                                preference: UserPreference, llm_logger=None, source_text: str = None) -> Dict[str, Any]:
        """Apply a single preference and return match result"""
        
        # Get relevant document elements based on preference type
        elements = await self._get_elements_by_type(profile, preference.preference_type, preference.target_values, llm_logger, source_text)
        
        # PERFORMANCE OPTIMIZATION: Override expensive strategies for appropriate preference types
        effective_strategy = preference.match_strategy
        
        # Override strategies based on preference type for better performance
        if preference.match_strategy in [MatchStrategy.SEMANTIC, MatchStrategy.AI_CLASSIFICATION]:
            if preference.preference_type in ['document_type', 'source']:
                # Use exact matching for categorical preferences
                effective_strategy = MatchStrategy.EXACT
                print(f"   🚀 PERFORMANCE: Using EXACT matching for {preference.preference_type} (was {preference.match_strategy.value})")
                
            elif preference.preference_type in ['structure', 'difficulty']:
                # Use fuzzy matching for structural and difficulty preferences
                effective_strategy = MatchStrategy.FUZZY  
                print(f"   🚀 PERFORMANCE: Using FUZZY matching for {preference.preference_type} (was {preference.match_strategy.value})")
                
            elif preference.preference_type in ['content_type', 'topic'] and preference.match_strategy == MatchStrategy.AI_CLASSIFICATION:
                # Downgrade AI to semantic for content/topic (still expensive but better than AI)
                effective_strategy = MatchStrategy.SEMANTIC
                print(f"   🚀 PERFORMANCE: Downgrading AI_CLASSIFICATION to SEMANTIC for {preference.preference_type}")
        
        # Apply matching strategy
        matcher = self.matching_strategies.get(effective_strategy)
        if not matcher:
            return {'score': 0, 'matches': [], 'explanation': f"Unknown matching strategy: {effective_strategy}"}
        
        matches = []
        total_score = 0
        
        for element in elements:
            for target_value in preference.target_values:
                # Pass context including preference_type for optimized matching
                context = preference.context or {}
                context['preference_type'] = preference.preference_type
                
                if effective_strategy == MatchStrategy.SEMANTIC:
                    score = await matcher(target_value, element, context)
                else:
                    score = matcher(target_value, element, context)
                if score > 0:
                    matches.append({
                        'element': element,
                        'target': target_value,
                        'score': score
                    })
                    total_score += score
        
        # Normalize score
        normalized_score = min(1.0, total_score / len(preference.target_values)) if preference.target_values else 0
        
        explanation = f"{preference.preference_type} ({preference.match_strategy.value}): {len(matches)} matches, score: {normalized_score:.2f}"
        
        return {
            'score': normalized_score,
            'matches': matches,
            'explanation': explanation,
            'preference': {
                'preference_type': preference.preference_type,
                'match_strategy': preference.match_strategy.value,
                'target_values': preference.target_values,
                'action': preference.action.value,
                'weight': preference.weight,
                'context': preference.context
            }
        }
    
    async def _get_elements_by_type(self, profile: DocumentProfile, pref_type: str, target_values: List[str] = None, llm_logger=None, source_text: str = None) -> List[Dict]:
        """Get relevant elements from document profile based on preference type"""
        
        # Handle source preferences - should match against source metadata, not content
        if pref_type == 'source':
            doc_metadata = getattr(profile, 'metadata', {})
            source_value = doc_metadata.get('source', getattr(profile, 'source_filename', 'unknown'))
            return [{
                'title': source_value,
                'type': 'source',
                'domain': 'source'
            }]
        
        # Generalized type mapping - no hardcoded structural assumptions
        base_mapping = {
            'learning_approach': profile.learning_approaches,
        }
        
        # Handle document_type preferences - these should match against document metadata, not content
        if pref_type == 'document_type':
            # Create a synthetic element representing the document's type
            doc_metadata = getattr(profile, 'metadata', {})
            document_type = doc_metadata.get('type', 'unknown')
            
            # DEBUG: Log what we found in metadata
            print(f"   🔍 DEBUG: Document type preference - metadata keys: {list(doc_metadata.keys())}")
            print(f"   🔍 DEBUG: Document type from metadata: '{document_type}'")
            
            return [{
                'title': document_type,
                'type': 'document_type',
                'domain': 'document_metadata',
                'confidence': 1.0,
                'description': f'This document is classified as: {document_type}'
            }]
        
        elements = base_mapping.get(pref_type, [])
        
        # For novel preference types, use LLM once then switch to semantic matching
        if not elements and pref_type not in base_mapping:
            if target_values and source_text:
                # Check if we've already analyzed this preference type
                cache_key = f"{pref_type}_{hash(tuple(sorted(target_values)))}"
                
                if not hasattr(self, '_preference_strategy_cache'):
                    self._preference_strategy_cache = {}
                
                if cache_key not in self._preference_strategy_cache:
                    print(f"   🤖 Novel preference type '{pref_type}' detected - using LLM extraction (first time)")
                    elements, recommended_strategy = await self._extract_elements_with_llm_and_strategy(profile, pref_type, target_values, llm_logger, source_text)
                    
                    # Cache the strategy recommended by the LLM
                    self._preference_strategy_cache[cache_key] = {
                        'match_strategy': recommended_strategy,
                        'sample_elements': elements[:3] if elements else [],  # Keep samples for reference
                        'element_count': len(elements)
                    }
                    print(f"   💾 Cached strategy '{recommended_strategy.value}' for future '{pref_type}' preferences")
                else:
                    # Use the cached strategy with existing MatchStrategy system
                    print(f"   ⚡ Using cached strategy for '{pref_type}' (avoiding LLM call)")
                    cached_info = self._preference_strategy_cache[cache_key]
                    recommended_strategy = cached_info['match_strategy']
                    
                    # Use existing MatchStrategy matching logic instead of custom semantic matching
                    elements = await self._extract_elements_with_cached_strategy(profile, pref_type, target_values, recommended_strategy, cached_info['sample_elements'])
                    
            elif target_values and not source_text:
                print(f"   ⚠️ Novel preference type '{pref_type}' detected but no source text available - skipping LLM extraction")
                elements = []
            else:
                # Fallback to structural elements if no target values
                elements = profile.structural_elements
        
        # Check custom attributes with type safety
        if not elements and pref_type in profile.custom_attributes:
            custom_data = profile.custom_attributes[pref_type]
            elements = []
            
            # Handle different types in custom_attributes
            if isinstance(custom_data, list):
                for item in custom_data:
                    if isinstance(item, dict):
                        elements.append(item)
                    elif isinstance(item, str):
                        # Convert string to dict format
                        elements.append({
                            'title': item,
                            'type': pref_type,
                            'domain': 'custom_attribute',
                            'confidence': 0.8,
                            'value': item,
                            'source': 'custom_attributes'
                        })
            elif isinstance(custom_data, str):
                # Convert single string to dict format
                elements.append({
                    'title': custom_data,
                    'type': pref_type,
                    'domain': 'custom_attribute',
                    'confidence': 0.8,
                    'value': custom_data,
                    'source': 'custom_attributes'
                })
        
        return elements
    
    async def _extract_elements_with_llm_and_strategy(self, profile: DocumentProfile, preference_type: str, target_values: List[str], llm_logger=None, source_text: str = None) -> tuple[List[Dict], MatchStrategy]:
        """Use LLM to intelligently extract elements relevant to a novel preference type"""
        
        try:
            from services.llm_service import call_llm_async_with_retry
            import json
            
            # Use provided source text or fallback to profile attribute
            document_text = source_text or getattr(profile, 'source_text', '')
            if document_text:
                document_text = document_text[:5000]  # Limit to 5000 chars for efficiency
            else:
                print(f"   ⚠️ No source text available for LLM extraction of '{preference_type}'")
                return []
            
            # Create targeted prompt for element extraction AND strategy recommendation
            prompt = f"""
Analyze this document excerpt to extract elements specifically relevant to the preference type: "{preference_type}".

TARGET VALUES TO MATCH: {target_values}

DOCUMENT EXCERPT:
{document_text}

TASK 1: Extract ALL elements from this document that are relevant to "{preference_type}" preferences.
TASK 2: Recommend the best matching strategy for future comparisons of this preference type.

AVAILABLE MATCHING STRATEGIES:
- "exact": Use for categorical data, IDs, specific names (e.g., document types, author names, dates)
- "fuzzy": Use for terms that might have typos, variations, or partial matches (e.g., technical terms, concepts)  
- "semantic": Use for conceptual relationships, synonyms, related topics (e.g., content themes, learning approaches)
- "ai_classification": Use only for complex contextual relationships that need deep understanding

STRATEGY SELECTION GUIDELINES:
- Choose "exact" if target values are specific identifiers or categories
- Choose "fuzzy" if target values might have spelling variations or partial matches
- Choose "semantic" if target values represent concepts that could be expressed differently
- Choose "ai_classification" only if the relationships are too complex for the other strategies

EXAMPLES BY PREFERENCE TYPE:
- temporal/date preferences: Extract years, dates, publication info, time periods mentioned
- author preferences: Extract author names, contributors, researchers, institutions mentioned  
- learning_style preferences: Identify visual elements, step-by-step processes, examples, theoretical content
- difficulty preferences: Identify complexity indicators, prerequisite knowledge, advanced concepts
- format preferences: Identify presentation style, structure, formatting approaches

IMPORTANT:
- Only return elements that are actually present in the document
- Be specific about what you found and where
- Focus on elements that would help match the target values: {target_values}

Return JSON with: {{"elements": [...], "recommended_strategy": "exact|fuzzy|semantic|ai_classification"}}
For each element, provide: title, confidence (0.0-1.0), description, and domain.
"""
            
            # Use gpt-4.1-nano for this task (good balance of capability and cost)
            response = await call_llm_async_with_retry(
                model="gpt-4.1-nano",
                prompt=prompt,
                response_format="json_object",
                max_retries=2,
                llm_logger=llm_logger,
                schema_type="preference_element_extraction"  # New schema type
            )
            
            # Parse response
            result = json.loads(response) if isinstance(response, str) else response
            extracted_elements = result.get('elements', [])
            
            # Parse recommended strategy
            strategy_str = result.get('recommended_strategy', 'semantic').lower()
            strategy_map = {
                'exact': MatchStrategy.EXACT,
                'fuzzy': MatchStrategy.FUZZY, 
                'semantic': MatchStrategy.SEMANTIC,
                'ai_classification': MatchStrategy.AI_CLASSIFICATION
            }
            recommended_strategy = strategy_map.get(strategy_str, MatchStrategy.SEMANTIC)
            
            # Convert to standard element format with type safety
            elements = []
            for elem in extracted_elements:
                # Handle both dict and string elements
                if isinstance(elem, dict):
                    elements.append({
                        'title': elem.get('title', ''),
                        'type': preference_type,
                        'domain': elem.get('domain', 'llm_extracted'),
                        'confidence': float(elem.get('confidence', 0.7)),
                        'value': elem.get('value', elem.get('title', '')),
                        'description': elem.get('description', ''),
                        'source': 'llm_extraction'
                    })
                elif isinstance(elem, str):
                    # Convert string elements to dict format
                    elements.append({
                        'title': elem,
                        'type': preference_type,
                        'domain': 'llm_extracted',
                        'confidence': 0.7,
                        'value': elem,
                        'description': f'Extracted {preference_type}: {elem}',
                        'source': 'llm_extraction'
                    })
                else:
                    # Handle other types by converting to string
                    elem_str = str(elem)
                    elements.append({
                        'title': elem_str,
                        'type': preference_type,
                        'domain': 'llm_extracted',
                        'confidence': 0.5,
                        'value': elem_str,
                        'description': f'Extracted {preference_type}: {elem_str}',
                        'source': 'llm_extraction'
                    })
            
            print(f"   🤖 LLM extracted {len(elements)} elements for '{preference_type}' preference")
            return elements, recommended_strategy
            
        except Exception as e:
            print(f"   ❌ LLM extraction failed for '{preference_type}': {e}")
            # Fallback to structural elements on failure
            return profile.structural_elements[:10], MatchStrategy.FUZZY  # Limit fallback elements
    
    
    async def _extract_elements_with_cached_strategy(self, profile: DocumentProfile, preference_type: str, target_values: List[str], match_strategy: MatchStrategy, sample_elements: List[Dict]) -> List[Dict]:
        """Extract elements using cached matching strategy - fast path without LLM calls"""
        elements = []
        
        # Select appropriate candidate pool based on preference type
        if preference_type == 'content_type':
            candidate_elements = profile.content_types
        elif preference_type == 'topic':
            candidate_elements = profile.topics
        elif preference_type == 'difficulty':
            candidate_elements = profile.difficulty_indicators
        elif preference_type == 'learning_approach':
            candidate_elements = profile.learning_approaches
        else:
            # Default to structural elements for structural/heading preferences
            candidate_elements = profile.structural_elements
        
        # FALLBACK: If no elements found for this preference type, return empty
        # Note: Vector database chunks should be retrieved via similarity search, not from profile
        if not candidate_elements:
            print(f"   ⚠️  No {preference_type} elements found - preferences should use vector search for content matching")
            return []
        
        for target_value in target_values:
            best_matches = []
            
            # Use the existing MatchStrategy system
            for element in candidate_elements:
                score = 0.0
                
                if match_strategy == MatchStrategy.EXACT:
                    # Exact string matching
                    element_text = element.get('title', '') or element.get('value', '')
                    if element_text.lower() == target_value.lower():
                        score = 1.0
                    elif target_value.lower() in element_text.lower():
                        score = 0.8
                        
                elif match_strategy == MatchStrategy.FUZZY:
                    # Fuzzy string matching
                    score = self._fuzzy_match(target_value, element)
                    
                elif match_strategy == MatchStrategy.SEMANTIC:
                    # Semantic similarity using embeddings
                    score = await self._semantic_match(target_value, element)
                    
                elif match_strategy == MatchStrategy.AI_CLASSIFICATION:
                    # For AI classification, use semantic matching as proxy to avoid LLM calls
                    score = await self._semantic_match(target_value, element)
                
                # Collect good matches
                if score > 0.6:  # Threshold for considering a match
                    best_matches.append({
                        'element': element,
                        'score': score
                    })
            
            # Sort by score and take top matches
            best_matches.sort(key=lambda x: x['score'], reverse=True)
            for match in best_matches[:3]:  # Take top 3 matches per target
                element = match['element'].copy()
                element.update({
                    'type': preference_type,
                    'confidence': match['score'],
                    'source': f'cached_strategy_{match_strategy.value}',
                    'target_value': target_value
                })
                elements.append(element)
        
        print(f"   ⚡ Cached strategy '{match_strategy.value}' found {len(elements)} elements for '{preference_type}'")
        return elements
    
    
    async def _semantic_match(self, target: str, element: Dict, context: Dict = None) -> float:
        """Semantic similarity matching using cached embeddings - OPTIMIZED"""
        try:
            # Use cached embeddings if available
            if hasattr(self, '_embedding_cache') and self._embedding_cache:
                # Extract element text WITHOUT calling LLM (critical fix)
                element_texts = []
                for field in ['title', 'description', 'type']:
                    text = element.get(field, '')
                    if text and isinstance(text, str) and len(text.strip()) > 2:
                        element_texts.append(text.strip()[:50])
                
                best_similarity = 0.0
                
                # Try to find cached embeddings with consistent key format
                target_key = f"text_{str(target).strip()[:50]}"
                target_embedding = self._embedding_cache.get(target_key)
                
                if target_embedding:
                    print(f"   🔍 CACHED similarity: '{target}' found in cache")
                    for element_text in element_texts:
                        element_key = f"text_{element_text}"
                        element_embedding = self._embedding_cache.get(element_key)
                        
                        if element_embedding:
                            # Calculate cosine similarity
                            import numpy as np
                            similarity = np.dot(target_embedding, element_embedding) / (
                                np.linalg.norm(target_embedding) * np.linalg.norm(element_embedding)
                            )
                            
                            similarity = max(0.0, min(1.0, similarity))
                            best_similarity = max(best_similarity, similarity)
                
                if best_similarity > 0:
                    print(f"   🔍 CACHED similarity: '{target}' = {best_similarity:.3f}")
                    return float(best_similarity)
            
            # CRITICAL: Cache miss - debug and use fallback
            cache_keys = list(self._embedding_cache.keys())[:5] if hasattr(self, '_embedding_cache') else []
            print(f"   ⚠️  CACHE MISS for '{target}' (key: '{target_key}')")
            print(f"   🔍 Cache has {len(cache_keys)} keys, first 5: {cache_keys}")
            return self._fallback_semantic_match(target, element)
            
        except Exception as e:
            print(f"   ❌ Semantic matching failed: {e}")
            return self._fallback_semantic_match(target, element)
    
    def _fallback_semantic_match(self, target: str, element: Dict) -> float:
        """Fallback semantic matching using word overlap"""
        element_text = str(element.get('title', element.get('type', element.get('domain', ''))))
        
        # Simple keyword overlap
        target_words = set(target.lower().split())
        element_words = set(element_text.lower().split())
        
        if not target_words:
            return 0.0
        
        overlap = len(target_words.intersection(element_words))
        return overlap / len(target_words)
    
    def _ai_classification_match(self, target: str, element: Dict, context: Dict) -> float:
        """
        Enhanced AI-powered classification matching using LLM function calling
        This is the core of universal generalizability - the AI determines relevance for any preference type
        """
        import asyncio
        
        
        try:
            # Run the async AI matching function
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # We're already in an async context, create a new task
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    future = executor.submit(asyncio.run, self._ai_classification_match_async(target, element, context))
                    matches, confidence, reasoning = future.result(timeout=5)  # PERFORMANCE: Reduced timeout from 30s to 5s
            else:
                # No event loop running, safe to use asyncio.run
                matches, confidence, reasoning = asyncio.run(self._ai_classification_match_async(target, element, context))
            
            print(f"   🤖 AI Classification: '{target}' vs '{element.get('title', element.get('type', 'unknown'))}'")
            print(f"      Matches: {matches}, Confidence: {confidence:.2f}")
            print(f"      Reasoning: {reasoning}")
            
            return confidence if matches else 0.0
            
        except Exception as e:
            print(f"   ❌ AI classification failed: {e}")
            # PERFORMANCE: Return 0 for AI failures to avoid expensive fallbacks
            print(f"   🚀 FALLBACK: Skipping failed AI classification (score=0)")
            return 0.0
    
    async def _ai_classification_match_async(self, target: str, element: Dict, context: Dict) -> tuple:
        """
        Async AI classification matching with enhanced prompting for universal generalizability
        """
        try:
            from services.llm_service import call_llm_async_with_retry
            from config.settings import MODEL_CONFIG
            import json
            
            # Extract element information for analysis
            element_info = {
                'title': element.get('title', ''),
                'type': element.get('type', ''),
                'domain': element.get('domain', ''),
                'level': element.get('level', ''),
                'description': element.get('description', ''),
                'confidence': element.get('confidence', 1.0),
                'source': element.get('source', 'unknown')
            }
            
            # Create comprehensive matching prompt
            matching_prompt = f"""
You are an expert educational content matcher. Your task is to determine if a document element matches a user's learning preference with high accuracy.

USER PREFERENCE TARGET: "{target}"
DOCUMENT ELEMENT: {json.dumps(element_info, indent=2)}
MATCHING CONTEXT: {json.dumps(context, indent=2)}

UNIVERSAL MATCHING ANALYSIS:
Your job is to determine semantic and conceptual relevance between the user's preference target and the document element. Consider:

1. DIRECT MATCHING: Does the element directly contain or relate to the target?
2. SEMANTIC MATCHING: Are they conceptually related or synonymous?
3. CONTEXTUAL MATCHING: Within the educational context, would this element satisfy the user's preference?
4. HIERARCHICAL MATCHING: For structural preferences, consider parent-child relationships
5. DOMAIN MATCHING: For topic preferences, consider domain expertise and subject areas

EXAMPLES OF GOOD MATCHES:
- Target: "mathematical" → Element with type "formula" or title containing equations
- Target: "chapter 3" → Element with numbering "3" or title "Chapter 3"
- Target: "examples" → Element with type "example" or description mentioning illustrations
- Target: "advanced" → Element with high difficulty indicators or complex terminology
- Target: "economics" → Element in economics domain or containing economic concepts

SCORING GUIDELINES:
- 0.9-1.0: Perfect match (exact or very strong semantic match)
- 0.7-0.8: Good match (clear conceptual relationship)
- 0.5-0.6: Moderate match (some relevance but not ideal)
- 0.3-0.4: Weak match (minimal relevance)
- 0.0-0.2: No match (irrelevant or contradictory)

Analyze the relationship and determine:
1. Does this element match the user's preference target?
2. What is your confidence score (0.0-1.0)?
3. What is your reasoning?

Respond with JSON containing: {{"matches": boolean, "confidence": float, "reasoning": string}}
"""
            
            # Use appropriate model for classification
            model = MODEL_CONFIG.get("classification_tasks", "gpt-4o-mini")
            
            response = await call_llm_async_with_retry(
                model=model,
                prompt=matching_prompt,
                response_format="json_object",
                max_retries=2,
                schema_type="preference_matching"
            )
            
            # Parse response
            result = json.loads(response)
            matches = result.get('matches', False)
            confidence = float(result.get('confidence', 0.0))
            reasoning = result.get('reasoning', 'No reasoning provided')
            
            # Ensure confidence is within valid range
            confidence = max(0.0, min(1.0, confidence))
            
            return matches, confidence, reasoning
            
        except Exception as e:
            print(f"   ❌ AI classification async failed: {e}")
            # Return conservative fallback
            return False, 0.0, f"AI classification failed: {str(e)}"
    
    
    

# Example usage and integration
async def process_generalized_preferences(text: str, raw_preferences: str) -> Dict[str, Any]:
    """
    Process document with generalized preference system
    
    Args:
        text: Document text
        raw_preferences: Natural language preferences
    
    Returns:
        Processed results with matching scores and filtered content
    """
    
    # 1. Analyze document comprehensively
    analyzer = GeneralizedDocumentAnalyzer()
    profile = analyzer.analyze_document(text)
    
    # 2. Convert natural language to structured preferences
    # (This would be enhanced with LLM-powered parsing)
    preferences = await parse_natural_language_preferences(raw_preferences, profile)
    
    # 3. Apply preferences
    matcher = PreferenceMatcher()
    results = await matcher.apply_preferences(profile, preferences)
    
    return {
        'document_profile': profile,
        'preferences_applied': preferences,
        'matching_results': results,
        'overall_score': sum(results['scores'].values()),
        'explanations': results['explanations']
    }

async def parse_natural_language_preferences(raw_input: str, profile: DocumentProfile, llm_logger=None) -> List[UserPreference]:
    """
    Convert natural language to UserPreference objects using LLM with function calling
    Enhanced to handle any n number of preferences of any k types with robust validation
    """
    if not raw_input or not raw_input.strip():
        return []
    
    try:
        from services.llm_service import call_llm_async_with_retry
        from config.settings import MODEL_CONFIG
        import json
        
        # Extract available sources and structural elements from document profile
        available_sources = []
        structural_elements = []
        content_types = []
        topics = []
        
        # Process structural elements
        for elem in profile.structural_elements:
            if isinstance(elem, dict):
                if 'source' in elem:
                    available_sources.append(elem['source'])
                if 'title' in elem or 'type' in elem:
                    structural_elements.append({
                        'type': elem.get('type', 'unknown'),
                        'title': elem.get('title', ''),
                        'numbering': elem.get('numbering', '')
                    })
        
        # Process content types
        for ct in profile.content_types:
            if isinstance(ct, dict) and 'type' in ct:
                content_types.append(ct['type'])
        
        # Process topics
        for topic in profile.topics:
            if isinstance(topic, dict) and 'domain' in topic:
                topics.append(topic['domain'])
        
        available_sources = list(set(available_sources))  # Unique sources
        
        # Enhanced prompt with better structure and examples
        prompt = f"""
You are an expert educational preference analyzer. Your task is to extract ALL learning preferences from user instructions and convert them into structured UserPreference objects.

User Instructions: "{raw_input}"

DOCUMENT CONTEXT:
- Available Sources: {available_sources if available_sources else ['document']}
- Structural Elements: {structural_elements[:5] if structural_elements else []}
- Content Types: {content_types if content_types else ['general']}
- Topics: {topics if topics else ['general']}

COMPREHENSIVE PREFERENCE EXTRACTION:
Extract ANY and ALL preferences mentioned, including but not limited to:

1. SOURCE PREFERENCES: Which documents/files to use or avoid
2. DOCUMENT TYPE PREFERENCES: Specific document formats or sources (lecture_slides, textbook, homework, notes, reference, worksheets, problem_sets, assignments, manuals, guides)
3. STRUCTURAL PREFERENCES: Specific chapters, sections, parts, appendices within documents
4. CONTENT TYPE PREFERENCES: Type of educational content (mathematical, examples, definitions, proofs, figures, exercises, explanations)
5. TOPIC PREFERENCES: Specific subjects, concepts, or domains
6. DIFFICULTY PREFERENCES: Beginner, intermediate, advanced, or complexity levels
7. LEARNING STYLE PREFERENCES: Visual, theoretical, practical, step-by-step
8. FORMAT PREFERENCES: Examples vs theory, detailed vs summary, visual vs text
9. PURPOSE PREFERENCES: Exam preparation, understanding, reference, review
10. TEMPORAL PREFERENCES: Recent content, specific time periods
11. AUTHOR/CONTRIBUTOR PREFERENCES: Specific authors or institutions
12. CUSTOM PREFERENCES: Any other specific requirements or constraints

PREFERENCE SPECIFICATION:
For each preference found, determine:
- preference_type: Descriptive name (e.g., "source", "document_type", "chapter", "content_type", "difficulty", "learning_approach", "purpose", etc.)
- action: "prioritize" (boost relevance), "deprioritize" (reduce relevance), "include" (must have), "exclude" (must not have)
- target_values: Array of specific values to match (be precise and comprehensive)
- weight: Importance from 0.1 to 1.0 (0.9-1.0 for explicit requirements, 0.6-0.8 for preferences, 0.3-0.5 for mild preferences)
- match_strategy: "semantic" (meaning-based similarity), "ai_classification" (AI determines relevance)

EXAMPLES WITH CLEAR DISTINCTION:
- "only use Chapter 3" → {{"preference_type": "chapter", "action": "include", "target_values": ["3", "Chapter 3"], "weight": 0.9, "match_strategy": "semantic"}}
- "prefer lecture slides" → {{"preference_type": "document_type", "action": "prioritize", "target_values": ["lecture_slides"], "weight": 0.8, "match_strategy": "semantic"}}
- "prefer homework and worksheets" → {{"preference_type": "document_type", "action": "prioritize", "target_values": ["homework", "worksheets", "problem_sets"], "weight": 0.8, "match_strategy": "semantic"}}
- "focus on textbooks only" → {{"preference_type": "document_type", "action": "include", "target_values": ["textbook", "textbooks"], "weight": 0.9, "match_strategy": "semantic"}}
- "focus on mathematical content" → {{"preference_type": "content_type", "action": "prioritize", "target_values": ["mathematical", "math", "formula", "equation"], "weight": 0.8, "match_strategy": "semantic"}}
- "prefer examples and exercises" → {{"preference_type": "content_type", "action": "prioritize", "target_values": ["examples", "exercises", "practice problems"], "weight": 0.8, "match_strategy": "semantic"}}
- "avoid advanced topics" → {{"preference_type": "difficulty", "action": "exclude", "target_values": ["advanced", "complex", "sophisticated"], "weight": 0.7, "match_strategy": "ai_classification"}}
- "prefer examples over theory" → {{"preference_type": "content_format", "action": "prioritize", "target_values": ["example", "case study", "illustration"], "weight": 0.6, "match_strategy": "semantic"}}

IMPORTANT DISTINCTION:
- Document Type: The FORMAT or KIND of document (lecture_slides, homework, textbook, notes, worksheets, assignments, manuals)
- Content Type: The TYPE of educational material WITHIN documents (mathematical content, examples, definitions, exercises, explanations)

Return a JSON object with a "preferences" array containing ALL extracted preferences.
"""
        
        # Use the appropriate model for preference parsing
        model = MODEL_CONFIG.get("classification_tasks", "gpt-4.1-nano")
        
        # Call LLM with structured output
        response = await call_llm_async_with_retry(
            model=model,
            prompt=prompt,
            response_format="json_object",
            max_retries=3,  # Increased retries for better reliability
            llm_logger=llm_logger,
            schema_type="preference_parsing"
        )
        
        # Parse and validate the response
        try:
            parsed_data = json.loads(response)
        except json.JSONDecodeError as e:
            if llm_logger:
                llm_logger.error(f"Failed to parse JSON response: {response[:500]}...")
            print(f"⚠️ JSON parsing failed, using fallback: {e}")
            return _parse_preferences_fallback(raw_input)
        
        preferences = []
        raw_preferences = parsed_data.get('preferences', [])
        
        if not raw_preferences:
            print(f"⚠️ No preferences extracted from LLM, using fallback")
            return _parse_preferences_fallback(raw_input)
        
        # Convert parsed data to UserPreference objects with robust validation
        for i, pref_data in enumerate(raw_preferences):
            try:
                # Validate required fields
                if not isinstance(pref_data, dict):
                    continue
                
                preference_type = pref_data.get('preference_type', '').strip()
                target_values = pref_data.get('target_values', [])
                action_str = pref_data.get('action', 'include').lower().strip()
                
                # Skip invalid preferences
                if not preference_type or not target_values:
                    continue
                
                # Ensure target_values is a list of non-empty strings
                if isinstance(target_values, str):
                    target_values = [target_values]
                target_values = [str(val).strip() for val in target_values if str(val).strip()]
                
                if not target_values:
                    continue
                
                # Map and validate match strategy
                match_strategy_map = {
                    'semantic': MatchStrategy.SEMANTIC,
                    'ai_classification': MatchStrategy.AI_CLASSIFICATION,
                }
                match_strategy_str = pref_data.get('match_strategy', 'semantic').lower().strip()
                match_strategy = match_strategy_map.get(match_strategy_str)
                
                # Skip preferences with invalid match strategies
                if match_strategy is None:
                    print(f"[warn] Skipping invalid preference: {pref_data} - '{match_strategy_str}' is not a valid MatchStrategy")
                    continue
                
                # Map and validate action
                action_map = {
                    'prioritize': PreferenceAction.PRIORITIZE,
                    'deprioritize': PreferenceAction.DEPRIORITIZE,
                    'include': PreferenceAction.INCLUDE,
                    'exclude': PreferenceAction.EXCLUDE
                }
                action = action_map.get(action_str, PreferenceAction.INCLUDE)
                
                # Validate and clamp weight
                try:
                    weight = float(pref_data.get('weight', 0.7))
                    weight = max(0.1, min(1.0, weight))  # Clamp between 0.1 and 1.0
                except (ValueError, TypeError):
                    weight = 0.7  # Default weight
                
                # Create preference object
                preference = UserPreference(
                    preference_type=preference_type,
                    match_strategy=match_strategy,
                    target_values=target_values,
                    action=action,
                    weight=weight,
                    context=pref_data.get('context', {})
                )
                
                preferences.append(preference)
                
                if llm_logger:
                    llm_logger.info(f"Created preference {i+1}: {preference_type} ({action.value}) -> {target_values[:3]} (weight: {weight:.2f})")
                
            except Exception as e:
                if llm_logger:
                    llm_logger.error(f"Error parsing preference {i+1}: {e}")
                print(f"⚠️ Skipping invalid preference {i+1}: {e}")
                continue
        
        # If no valid preferences were created, use fallback
        if not preferences:
            print(f"⚠️ No valid preferences created from LLM output, using fallback")
            return _parse_preferences_fallback(raw_input)
        
        if llm_logger:
            llm_logger.info(f"Successfully parsed {len(preferences)} preferences from: '{raw_input[:100]}...'")
        
        print(f"✅ Parsed {len(preferences)} user preferences:")
        for pref in preferences:
            print(f"   - {pref.preference_type} ({pref.action.value}): {pref.target_values[:2]} (weight: {pref.weight:.2f})")
        
        return preferences
        
    except Exception as e:
        if llm_logger:
            llm_logger.error(f"LLM preference parsing failed: {e}")
        print(f"❌ LLM preference parsing failed: {e}")
        print(f"🔄 Using fallback rule-based parsing...")
        return _parse_preferences_fallback(raw_input)

def _parse_preferences_fallback(raw_input: str) -> List[UserPreference]:
    """Fallback parsing when LLM is unavailable"""
    print(f"🔄 LLM parsing failed, returning empty preferences for: '{raw_input[:100]}...'")
    return []

# Global instances
document_analyzer = GeneralizedDocumentAnalyzer()
preference_matcher = PreferenceMatcher()