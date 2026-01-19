#!/usr/bin/env python3
"""
Test script for Google Gemini structure generation function calling.
This tests the course structure generation functionality.
"""

import os
import json
import sys
from services.llm_service import call_google_llm

def test_structure_generation():
    """Test the Google Gemini structure generation function calling"""
    
    # Check if GOOGLE_API_KEY is set
    if not os.getenv("GOOGLE_API_KEY"):
        print("❌ GOOGLE_API_KEY environment variable not set")
        print("Please set your Google API key to test function calling")
        return False
    
    print("🧪 Testing Google Gemini Structure Generation...")
    
    # Test prompt for structure generation (similar to what course_service uses)
    test_prompt = """
    You are a WORLD-CLASS INSTRUCTIONAL DESIGNER with expertise from Khan Academy, Coursera, and MIT OpenCourseWare.
    
    Create a course structure for "Introduction to Machine Learning" based on these topics:
    - Basic concepts of AI and ML
    - Supervised learning algorithms
    - Data preprocessing
    
    Return JSON with this EXACT format:
    {
    "course_title": "Clear, descriptive title",
    "sections": [
        {
        "section_title": "Section 1: Foundation",
        "section_goal": "Learning objective for this section",
        "subsections": [
            {
            "subsection_title": "Understanding Machine Learning",
            "guideline": "Learning directive",
            "transitional_hook": "Narrative link",
            "key_terms_for_retrieval": ["machine learning", "AI"],
            "critical_questions_to_answer": ["What is ML?", "How does it work?"],
            "suggested_content_type": "Explanatory Text",
            "enhancement_suggestions": [
                {
                "type": "Interactive Diagram",
                "description": "Visual representation of ML concepts"
                }
            ],
            "assessment_prompts": ["Create questions about ML basics"]
            }
        ]
        }
    ]
    }
    """
    
    try:
        print("📤 Sending structure generation request to Gemini...")
        content, rate_info = call_google_llm(
            model="gemini-2.0-flash",
            prompt=test_prompt,
            response_format="json_object",
            schema_type="structure"
        )
        
        print("📥 Received response from Gemini")
        print(f"📊 Response length: {len(content)} characters")
        
        # Try to parse the JSON
        try:
            parsed_json = json.loads(content)
            print("✅ JSON parsing successful!")
            
            # Check required fields for structure
            if "course_title" in parsed_json:
                print("✅ Field 'course_title' present")
            else:
                print("❌ Field 'course_title' missing")
                return False
                
            if "sections" in parsed_json and isinstance(parsed_json["sections"], list):
                print(f"✅ Sections is an array with {len(parsed_json['sections'])} sections")
                
                # Check first section structure
                if parsed_json["sections"]:
                    section = parsed_json["sections"][0]
                    required_section_fields = ["section_title", "section_goal", "subsections"]
                    for field in required_section_fields:
                        if field in section:
                            print(f"✅ Section field '{field}' present")
                        else:
                            print(f"❌ Section field '{field}' missing")
                            return False
                    
                    # Check subsection structure
                    if section.get("subsections") and isinstance(section["subsections"], list):
                        subsection = section["subsections"][0]
                        required_subsection_fields = [
                            "subsection_title", "guideline", "transitional_hook",
                            "key_terms_for_retrieval", "critical_questions_to_answer",
                            "suggested_content_type", "enhancement_suggestions", "assessment_prompts"
                        ]
                        for field in required_subsection_fields:
                            if field in subsection:
                                print(f"✅ Subsection field '{field}' present")
                            else:
                                print(f"❌ Subsection field '{field}' missing")
                                return False
            else:
                print("❌ Sections is not an array")
                return False
            
            print("\n🎉 Structure generation test PASSED!")
            print("✅ Valid JSON structure generated")
            print("✅ All required fields present")
            print("✅ Correct nested structure")
            
            # Show a sample of the structure
            print("\n📋 Sample structure preview:")
            print("Course title:", parsed_json.get("course_title", "N/A"))
            if parsed_json.get("sections"):
                print("First section:", parsed_json["sections"][0].get("section_title", "N/A"))
                if parsed_json["sections"][0].get("subsections"):
                    print("First subsection:", parsed_json["sections"][0]["subsections"][0].get("subsection_title", "N/A"))
            
            return True
            
        except json.JSONDecodeError as e:
            print(f"❌ JSON parsing failed: {e}")
            print("📄 Raw response:")
            print(content[:500] + "..." if len(content) > 500 else content)
            return False
            
    except Exception as e:
        print(f"❌ Structure generation test failed: {e}")
        return False

if __name__ == "__main__":
    print("🚀 Starting Gemini Structure Generation Test")
    print("=" * 50)
    
    # Test structure generation
    structure_success = test_structure_generation()
    
    print("\n" + "=" * 50)
    print("📊 Test Results:")
    print(f"Structure Generation: {'✅ PASS' if structure_success else '❌ FAIL'}")
    
    if structure_success:
        print("\n🎉 Structure generation test PASSED! Function calling works for course structure.")
        sys.exit(0)
    else:
        print("\n❌ Structure generation test FAILED. Check the implementation.")
        sys.exit(1) 