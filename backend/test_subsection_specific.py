#!/usr/bin/env python3
"""
Test script to verify that subsection content generation (like "Decoding the 10-K") 
correctly generates educational content instead of course structure.
"""

import os
import json
import sys
from services.llm_service import call_google_llm

def test_subsection_content_generation():
    """Test that a subsection like 'Decoding the 10-K' generates content, not structure"""
    
    # Check if GOOGLE_API_KEY is set
    if not os.getenv("GOOGLE_API_KEY"):
        print("❌ GOOGLE_API_KEY environment variable not set")
        print("Please set your Google API key to test function calling")
        return False
    
    print("🧪 Testing Subsection Content Generation: 'Decoding the 10-K'")
    print("=" * 70)
    
    # Simulate the exact type of prompt used for subsection content generation
    # This is similar to what course_routes.py would generate
    subsection_prompt = """
    You are a WORLD-CLASS EDUCATIONAL CONTENT CREATOR tasked with producing content that exceeds Khan Academy and Coursera quality standards.

    **ARCHITECTURAL BLUEPRINT:**
    Title: Decoding the 10-K: The Architect's Blueprint
    Guidelines: Articulate the purpose of US GAAP and identify the three core financial statements and key sections within a 10-K report
    Content Type: Conceptual Introduction
    Transitional Hook: Before we can analyze any company, we must first learn the language it speaks: the language of accounting.
    Key Concepts to Address: Why is a standardized set of accounting principles like US GAAP necessary for capital markets to function?, What distinct story does each financial statement tell, and why do you need all three for a complete picture?, How does the MD&A section provide context that the raw financial numbers cannot?
    Enhancement Suggestions: [{'type': 'Interactive Diagram', 'description': 'An interactive diagram of a 10-K document'}, {'type': 'Analogy', 'description': 'Use the analogy of a doctor check-up for a company'}]
    Assessment Prompts: ['Explain to a non-financial person why a standardized accounting system like GAAP is essential for investors.', 'A company files a 10-Q instead of a 10-K for its fourth quarter. Analyze the potential implications.']

    **SOURCE MATERIALS:**
    The 10-K is an annual report required by the SEC that provides a comprehensive overview of a company's business and financial condition. US GAAP (Generally Accepted Accounting Principles) provides the standardized framework for financial reporting...

    Return your response as a single, valid JSON object matching this EXACT structure. Fulfill the assessment prompts when creating the 'quiz' and 'flashcards' arrays.

    {
    "content": "## Decoding the 10-K: The Architect's Blueprint\\n\\n[Content explaining the 10-K and GAAP...]",
    "quiz": [
        {
        "question": "[Question about GAAP importance]",
        "options": ["Option 1", "Option 2", "Option 3", "Option 4"],
        "answer": "[Correct option]",
        "explanations": {
            "Option 1": "[Explanation]",
            "Option 2": "[Explanation]",
            "Option 3": "[Explanation]",
            "Option 4": "[Explanation]"
        }
        }
    ],
    "flashcards": [
        {
        "term": "[Term about 10-K or GAAP]",
        "definition": "[Definition]"
        }
    ]
    }

    **EXECUTION STANDARDS:**
    - The content field must start with "## Decoding the 10-K: The Architect's Blueprint" followed by two newlines
    - Generate 2-3 quiz questions spanning multiple cognitive levels
    - Create 1-2 flashcards that reinforce key concepts
    - Ground ALL content in the provided source material
    """
    
    try:
        print("📤 Sending subsection content request to Gemini...")
        print("🔍 This should generate CONTENT (quiz/flashcards), NOT structure (course_title/sections)")
        
        content, rate_info = call_google_llm(
            model="gemini-2.0-flash",
            prompt=subsection_prompt,
            response_format="json_object",
            schema_type="content"
        )
        
        print("📥 Received response from Gemini")
        print(f"📊 Response length: {len(content)} characters")
        
        # Try to parse the JSON
        try:
            parsed_json = json.loads(content)
            print("✅ JSON parsing successful!")
            
            # Check that it's CONTENT generation (not structure generation)
            has_content_fields = all(field in parsed_json for field in ["content", "quiz", "flashcards"])
            has_structure_fields = any(field in parsed_json for field in ["course_title", "sections"])
            
            if has_content_fields and not has_structure_fields:
                print("✅ CORRECT: Generated educational content structure")
                print(f"✅ Content field present: {len(parsed_json['content'])} characters")
                print(f"✅ Quiz field present: {len(parsed_json['quiz'])} questions")
                print(f"✅ Flashcards field present: {len(parsed_json['flashcards'])} cards")
                print("✅ NO course_title or sections fields (as expected)")
                
                # Verify content starts correctly
                content_text = parsed_json.get("content", "")
                if content_text.startswith("## Decoding the 10-K"):
                    print("✅ Content starts with correct subsection title")
                else:
                    print(f"⚠️  Content starts with: {content_text[:50]}...")
                
                print("\n📋 Sample output:")
                print(f"Content preview: {content_text[:150]}...")
                if parsed_json["quiz"]:
                    print(f"First quiz question: {parsed_json['quiz'][0].get('question', 'N/A')[:80]}...")
                if parsed_json["flashcards"]:
                    print(f"First flashcard: {parsed_json['flashcards'][0].get('term', 'N/A')}")
                
                print("\n🎉 SUBSECTION CONTENT GENERATION TEST PASSED!")
                print("✅ Correctly identified as content generation (not structure)")
                print("✅ Generated proper educational content with quiz and flashcards")
                print("✅ No course structure fields present")
                return True
                
            elif has_structure_fields:
                print("❌ WRONG: Generated course structure instead of content!")
                print(f"❌ Found course_title: {'course_title' in parsed_json}")
                print(f"❌ Found sections: {'sections' in parsed_json}")
                print("❌ This should have been content generation, not structure generation")
                
                print("\n📄 Actual response structure:")
                print(f"Keys: {list(parsed_json.keys())}")
                return False
            else:
                print("❌ INVALID: Missing required fields")
                print(f"Has content fields: {has_content_fields}")
                print(f"Has structure fields: {has_structure_fields}")
                print(f"Keys found: {list(parsed_json.keys())}")
                return False
                
        except json.JSONDecodeError as e:
            print(f"❌ JSON parsing failed: {e}")
            print("📄 Raw response:")
            print(content[:500] + "..." if len(content) > 500 else content)
            return False
            
    except Exception as e:
        print(f"❌ Test failed: {e}")
        return False

if __name__ == "__main__":
    print("🚀 Testing Subsection Content Generation Fix")
    print("This test verifies that subsections like 'Decoding the 10-K' generate")
    print("educational content (quiz/flashcards) instead of course structure.")
    print()
    
    success = test_subsection_content_generation()
    
    print("\n" + "=" * 70)
    if success:
        print("🎉 SUCCESS! The detection logic fix is working correctly.")
        print("✅ Subsection content generation now works as expected.")
        print("✅ No more incorrect course structure generation for subsections.")
    else:
        print("❌ FAILURE! The detection logic still needs work.")
        print("❌ Subsections are still being misclassified.")
    
    sys.exit(0 if success else 1) 