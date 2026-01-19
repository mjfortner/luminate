#!/usr/bin/env python3
"""
Test script for Google Gemini function calling implementation.
This script tests whether the function calling produces valid, structured JSON.
"""

import os
import json
import sys
from services.llm_service import call_google_llm

def test_function_calling():
    """Test the Google Gemini function calling implementation"""
    
    # Check if GOOGLE_API_KEY is set
    if not os.getenv("GOOGLE_API_KEY"):
        print("❌ GOOGLE_API_KEY environment variable not set")
        print("Please set your Google API key to test function calling")
        return False
    
    print("🧪 Testing Google Gemini Function Calling...")
    
    # Test prompt for content generation
    test_prompt = """
    Create educational content about photosynthesis for high school students.
    Include:
    - Main content explaining the process
    - 2 quiz questions with 4 options each
    - 2 flashcards with key terms
    """
    
    try:
        print("📤 Sending request to Gemini with function calling...")
        content, rate_info = call_google_llm(
            model="gemini-2.0-flash",
            prompt=test_prompt,
            response_format="json_object",
            schema_type="content"
        )
        
        print("📥 Received response from Gemini")
        print(f"📊 Response length: {len(content)} characters")
        
        # Try to parse the JSON
        try:
            parsed_json = json.loads(content)
            print("✅ JSON parsing successful!")
            
            # Check required fields
            required_fields = ["content", "quiz", "flashcards"]
            for field in required_fields:
                if field in parsed_json:
                    print(f"✅ Field '{field}' present")
                else:
                    print(f"❌ Field '{field}' missing")
                    return False
            
            # Validate structure
            if isinstance(parsed_json.get("quiz"), list):
                print(f"✅ Quiz is an array with {len(parsed_json['quiz'])} questions")
            else:
                print("❌ Quiz is not an array")
                return False
                
            if isinstance(parsed_json.get("flashcards"), list):
                print(f"✅ Flashcards is an array with {len(parsed_json['flashcards'])} cards")
            else:
                print("❌ Flashcards is not an array")
                return False
            
            print("\n🎉 Function calling test PASSED!")
            print("✅ Valid JSON structure generated")
            print("✅ All required fields present")
            print("✅ Correct data types")
            
            # Show a sample of the content
            print("\n📋 Sample content preview:")
            print("Content:", parsed_json["content"][:100] + "...")
            if parsed_json["quiz"]:
                print("First quiz question:", parsed_json["quiz"][0].get("question", "N/A")[:80] + "...")
            if parsed_json["flashcards"]:
                print("First flashcard term:", parsed_json["flashcards"][0].get("term", "N/A"))
            
            return True
            
        except json.JSONDecodeError as e:
            print(f"❌ JSON parsing failed: {e}")
            print("📄 Raw response:")
            print(content[:500] + "..." if len(content) > 500 else content)
            return False
            
    except Exception as e:
        print(f"❌ Function calling test failed: {e}")
        return False

def test_text_mode():
    """Test regular text generation (non-function calling)"""
    print("\n🧪 Testing regular text generation...")
    
    try:
        content, rate_info = call_google_llm(
            model="gemini-2.0-flash",
            prompt="Explain photosynthesis in one paragraph.",
            response_format="text"
        )
        
        if content and len(content.strip()) > 50:
            print("✅ Text generation successful!")
            print(f"📝 Generated {len(content)} characters")
            return True
        else:
            print("❌ Text generation failed or too short")
            return False
            
    except Exception as e:
        print(f"❌ Text generation test failed: {e}")
        return False

if __name__ == "__main__":
    print("🚀 Starting Gemini Function Calling Tests")
    print("=" * 50)
    
    # Test function calling
    function_calling_success = test_function_calling()
    
    # Test regular text generation
    text_generation_success = test_text_mode()
    
    print("\n" + "=" * 50)
    print("📊 Test Results Summary:")
    print(f"Function Calling: {'✅ PASS' if function_calling_success else '❌ FAIL'}")
    print(f"Text Generation: {'✅ PASS' if text_generation_success else '❌ FAIL'}")
    
    if function_calling_success and text_generation_success:
        print("\n🎉 All tests PASSED! Function calling is working correctly.")
        sys.exit(0)
    else:
        print("\n❌ Some tests FAILED. Check the implementation.")
        sys.exit(1) 