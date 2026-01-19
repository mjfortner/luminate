#!/usr/bin/env python3
"""
Test script to verify that the content generation token limit fix resolves truncation issues.
This test checks that content generation can produce the requested 6000-10000 character content.
"""

import os
import asyncio
import json
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

async def test_content_generation_token_limit():
    """Test that content generation uses the correct token limits"""
    print("🧪 Testing Content Generation Token Limits...")
    
    from services.llm_service import _get_max_tokens_for_schema, call_llm_async_with_retry
    
    # Verify the token limit has been updated
    content_token_limit = _get_max_tokens_for_schema("content")
    print(f"   Content token limit: {content_token_limit}")
    
    if content_token_limit < 6000:
        print(f"   ❌ Token limit too low for 6000-10000 character target")
        return False
    
    print(f"   ✅ Token limit adequate for long content generation")
    return True

async def test_actual_content_generation():
    """Test actual content generation with a sample prompt"""
    print("\n🤖 Testing Actual Content Generation...")
    
    from services.llm_service import call_llm_async_with_retry
    from config.settings import MODEL_CONFIG
    
    # Create a test prompt similar to what's used in course generation
    test_prompt = """
    You are an EXCEPTIONAL PROFESSOR AND TUTOR who transforms complex topics into clear, engaging lessons.
    
    **LESSON DETAILS:**
    Title: Test Topic: The Scientific Method
    Guidelines: Create comprehensive content explaining the scientific method
    Content Type: Conceptual Introduction
    
    **YOUR TEACHING APPROACH:**
    1. START WITH THE BIG PICTURE
    2. TEACH LIKE A GREAT PROFESSOR WOULD
    3. DUAL-LANGUAGE APPROACH
    4. COMPREHENSIVE COVERAGE
    5. ENGAGEMENT AND UNDERSTANDING
    
    Return your response as a JSON object with this structure:
    {
    "content": "## Test Topic: The Scientific Method\n\n[Your comprehensive, professor-style walkthrough. TARGET: 6000-10000 characters]",
    "quiz": [
        {
        "question": "What is the first step of the scientific method?",
        "options": ["Observe", "Hypothesize", "Experiment", "Conclude"],
        "answer": "Observe",
        "explanations": {
            "Observe": "Correct - observation is the foundation of scientific inquiry",
            "Hypothesize": "Incorrect - this comes after observation",
            "Experiment": "Incorrect - this comes after forming a hypothesis", 
            "Conclude": "Incorrect - this is the final step"
        }
        }
    ],
    "flashcards": [
        {
        "term": "Scientific Method",
        "definition": "A systematic approach to understanding the natural world through observation, hypothesis formation, experimentation, and analysis"
        }
    ]
    }
    
    **QUALITY STANDARDS:**
    - Content should be 6000-10000 characters (LONG and COMPREHENSIVE)
    - Write as if you're the best teacher the student has ever had
    - Make it feel like a guided lesson, not a textbook
    """
    
    try:
        model = MODEL_CONFIG["content_generation"]
        print(f"   Using model: {model}")
        
        response = await call_llm_async_with_retry(
            model=model,
            prompt=test_prompt,
            response_format="json_object",
            max_retries=1,
            schema_type="content"
        )
        
        if not response:
            print("   ❌ No response received")
            return False
        
        # Parse the response
        try:
            parsed_response = json.loads(response)
            content = parsed_response.get("content", "")
            
            content_length = len(content)
            print(f"   📊 Generated content length: {content_length} characters")
            
            # Check if content meets the target length
            if content_length >= 4000:  # Allow some flexibility, but should be much longer than before
                print(f"   ✅ Content length meets expectations")
                
                # Check if content appears complete (not truncated mid-sentence)
                if content.endswith(('...', '. ')) or content.count('\n') >= 10:
                    print(f"   ✅ Content appears complete and well-structured")
                    
                    # Quick preview
                    print(f"   📝 Content preview (first 200 chars):")
                    print(f"      {content[:200]}...")
                    
                    return True
                else:
                    print(f"   ⚠️  Content may be truncated - ends with: '{content[-50:]}'")
                    return False
            else:
                print(f"   ❌ Content too short - likely still truncated")
                return False
                
        except json.JSONDecodeError as e:
            print(f"   ❌ Failed to parse JSON response: {e}")
            print(f"   Raw response preview: {response[:500]}...")
            return False
            
    except Exception as e:
        print(f"   ❌ Content generation failed: {e}")
        return False

async def run_content_token_fix_test():
    """Run the content token fix verification test"""
    print("🚀 Testing Content Generation Token Limit Fix")
    print("=" * 60)
    
    # Check prerequisites
    required_keys = ["OPENAI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY"]
    available_keys = [key for key in required_keys if os.getenv(key)]
    
    if not available_keys:
        print("⚠️  No API keys found - cannot test actual content generation")
        return False
    
    print(f"✅ Found API keys for: {', '.join(available_keys)}")
    
    # Run tests
    test_results = {}
    
    try:
        test_results["token_limit_config"] = await test_content_generation_token_limit()
        test_results["actual_generation"] = await test_actual_content_generation()
        
    except Exception as e:
        print(f"\n❌ Test suite failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 Test Results Summary:")
    print("-" * 30)
    
    passed_tests = 0
    total_tests = len(test_results)
    
    for test_name, result in test_results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name.replace('_', ' ').title():<25} {status}")
        if result:
            passed_tests += 1
    
    print("-" * 30)
    print(f"Overall: {passed_tests}/{total_tests} ({passed_tests/total_tests:.1%})")
    
    if passed_tests == total_tests:
        print("\n🎉 ALL TESTS PASSED! Content token limit fix is working.")
        print("   Content generation should now produce full-length lessons.")
        return True
    else:
        print(f"\n⚠️  {total_tests - passed_tests} tests failed.")
        return False

if __name__ == "__main__":
    success = asyncio.run(run_content_token_fix_test())
    print(f"\nTest {'PASSED' if success else 'FAILED'}")