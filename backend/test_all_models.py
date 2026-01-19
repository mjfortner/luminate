#!/usr/bin/env python3
"""
Test script for structured JSON generation across all model providers.
Tests OpenAI (JSON Schema), Anthropic (Tool Calling), and Google (Function Calling).
"""

import os
import json
import sys
from services.llm_service import call_openai_llm, call_anthropic_llm, call_google_llm

def test_model(model_name, call_function, model_display_name):
    """Test a specific model for both content and structure generation"""
    print(f"\n🧪 Testing {model_display_name}...")
    
    # Test 1: Educational Content Generation
    content_prompt = """
    Create educational content about photosynthesis for high school students.
    Include:
    - Main content explaining the process
    - 2 quiz questions with 4 options each
    - 2 flashcards with key terms
    """
    
    try:
        print(f"📤 Testing content generation with {model_display_name}...")
        content, _ = call_function(model_name, content_prompt, "json_object", schema_type="content")
        
        # Parse and validate content generation
        try:
            parsed = json.loads(content)
            content_valid = all(field in parsed for field in ["content", "quiz", "flashcards"])
            quiz_valid = isinstance(parsed.get("quiz"), list) and len(parsed["quiz"]) > 0
            flashcards_valid = isinstance(parsed.get("flashcards"), list) and len(parsed["flashcards"]) > 0
            
            if content_valid and quiz_valid and flashcards_valid:
                print(f"✅ Content generation: PASS ({len(parsed['quiz'])} quiz, {len(parsed['flashcards'])} flashcards)")
                content_success = True
            else:
                print(f"❌ Content generation: FAIL (missing fields or invalid structure)")
                content_success = False
        except json.JSONDecodeError as e:
            print(f"❌ Content generation: JSON PARSE ERROR - {e}")
            print(f"Raw response: {content[:200]}...")
            content_success = False
            
    except Exception as e:
        print(f"❌ Content generation: API ERROR - {e}")
        content_success = False
    
    # Test 2: Structure Generation
    structure_prompt = """
    You are a WORLD-CLASS INSTRUCTIONAL DESIGNER with expertise from Khan Academy, Coursera, and MIT OpenCourseWare.
    
    Create a course structure for "Introduction to Machine Learning":
    
    Return JSON with this EXACT format:
    {
    "course_title": "Clear, descriptive title",
    "sections": [
        {
        "section_title": "Section 1: Foundation",
        "section_goal": "Learning objective",
        "subsections": [
            {
            "subsection_title": "Understanding ML",
            "guideline": "Learning directive",
            "transitional_hook": "Narrative link",
            "key_terms_for_retrieval": ["machine learning", "AI"],
            "critical_questions_to_answer": ["What is ML?"],
            "suggested_content_type": "Explanatory Text",
            "enhancement_suggestions": [{"type": "Diagram", "description": "Visual aid"}],
            "assessment_prompts": ["Create ML questions"]
            }
        ]
        }
    ]
    }
    """
    
    try:
        print(f"📤 Testing structure generation with {model_display_name}...")
        content, _ = call_function(model_name, structure_prompt, "json_object", schema_type="structure")
        
        # Parse and validate structure generation
        try:
            parsed = json.loads(content)
            structure_valid = all(field in parsed for field in ["course_title", "sections"])
            sections_valid = isinstance(parsed.get("sections"), list) and len(parsed["sections"]) > 0
            
            if structure_valid and sections_valid and parsed["sections"]:
                section = parsed["sections"][0]
                subsection_valid = (
                    "subsections" in section and 
                    isinstance(section["subsections"], list) and 
                    len(section["subsections"]) > 0
                )
                if subsection_valid:
                    subsection = section["subsections"][0]
                    required_fields = [
                        "subsection_title", "guideline", "transitional_hook",
                        "key_terms_for_retrieval", "critical_questions_to_answer",
                        "suggested_content_type", "enhancement_suggestions", "assessment_prompts"
                    ]
                    fields_present = all(field in subsection for field in required_fields)
                    
                    if fields_present:
                        print(f"✅ Structure generation: PASS ({len(parsed['sections'])} sections)")
                        structure_success = True
                    else:
                        missing = [f for f in required_fields if f not in subsection]
                        print(f"❌ Structure generation: FAIL (missing subsection fields: {missing})")
                        structure_success = False
                else:
                    print(f"❌ Structure generation: FAIL (invalid subsections)")
                    structure_success = False
            else:
                print(f"❌ Structure generation: FAIL (missing course_title or sections)")
                structure_success = False
        except json.JSONDecodeError as e:
            print(f"❌ Structure generation: JSON PARSE ERROR - {e}")
            print(f"Raw response: {content[:200]}...")
            structure_success = False
            
    except Exception as e:
        print(f"❌ Structure generation: API ERROR - {e}")
        structure_success = False
    
    return content_success, structure_success

def main():
    print("🚀 Testing Structured JSON Generation Across All Models")
    print("=" * 70)
    
    # Test configuration
    models_to_test = []
    
    # Check which API keys are available
    if os.getenv("OPENAI_API_KEY"):
        models_to_test.append(("gpt-4o", call_openai_llm, "OpenAI GPT-4o"))
    else:
        print("⚠️  OPENAI_API_KEY not set, skipping OpenAI tests")
    
    if os.getenv("ANTHROPIC_API_KEY"):
        models_to_test.append(("claude-3-5-sonnet-20241022", call_anthropic_llm, "Anthropic Claude 3.5 Sonnet"))
    else:
        print("⚠️  ANTHROPIC_API_KEY not set, skipping Anthropic tests")
    
    if os.getenv("GOOGLE_API_KEY"):
        models_to_test.append(("gemini-2.0-flash", call_google_llm, "Google Gemini 2.0 Flash"))
    else:
        print("⚠️  GOOGLE_API_KEY not set, skipping Google tests")
    
    if not models_to_test:
        print("❌ No API keys found! Please set at least one of: OPENAI_API_KEY, ANTHROPIC_API_KEY, GOOGLE_API_KEY")
        return False
    
    # Run tests
    results = {}
    for model_name, call_function, display_name in models_to_test:
        try:
            content_success, structure_success = test_model(model_name, call_function, display_name)
            results[display_name] = {
                "content": content_success,
                "structure": structure_success,
                "overall": content_success and structure_success
            }
        except Exception as e:
            print(f"❌ {display_name}: FAILED - {e}")
            results[display_name] = {
                "content": False,
                "structure": False,
                "overall": False
            }
    
    # Summary
    print("\n" + "=" * 70)
    print("📊 Test Results Summary:")
    print("=" * 70)
    
    all_passed = True
    for model_name, result in results.items():
        status = "✅ PASS" if result["overall"] else "❌ FAIL"
        content_status = "✅" if result["content"] else "❌"
        structure_status = "✅" if result["structure"] else "❌"
        
        print(f"{model_name:30} | Content: {content_status} | Structure: {structure_status} | Overall: {status}")
        
        if not result["overall"]:
            all_passed = False
    
    print("=" * 70)
    
    if all_passed:
        print("🎉 ALL MODELS PASSED! Structured JSON generation works across all providers.")
        print("✅ No more malformed JSON issues with any fallback model!")
        return True
    else:
        print("❌ Some models failed. Check the implementation for those providers.")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1) 