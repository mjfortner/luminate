#!/usr/bin/env python3
"""
Test script for preference parsing improvements
"""
import asyncio
import sys
import os

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.generalized_preferences import parse_natural_language_preferences, DocumentProfile

async def test_preference_parsing():
    """Test the updated preference parsing system"""
    
    # Create a simple document profile for testing
    profile = DocumentProfile(
        structural_elements=[],
        content_types=[],
        topics=[],
        difficulty_indicators=[],
        learning_approaches=[],
        metadata={},
        custom_attributes={}
    )
    
    # Test cases including novel preference types
    test_cases = [
        "prefer lecture slides",
        "prefer homework and worksheets", 
        "focus on textbooks only",
        "prefer examples and exercises",
        "focus on mathematical content",
        "avoid notes and summaries",
        # Novel preference types to test generalizability
        "prefer recent content from 2023",
        "focus on visual learning materials", 
        "avoid content from certain authors",
        "prefer step-by-step explanations",
        "focus on practical applications only"
    ]
    
    print("🧪 Testing preference parsing with updated prompt...\n")
    
    for i, test_input in enumerate(test_cases, 1):
        print(f"Test {i}: '{test_input}'")
        try:
            preferences = await parse_natural_language_preferences(test_input, profile)
            
            if preferences:
                for pref in preferences:
                    print(f"  ✓ Type: {pref.preference_type}")
                    print(f"    Action: {pref.action.value}")
                    print(f"    Values: {pref.target_values}")
                    print(f"    Weight: {pref.weight}")
                    print(f"    Strategy: {pref.match_strategy.value}")
            else:
                print("  ❌ No preferences parsed")
                
        except Exception as e:
            print(f"  ❌ Error: {e}")
        
        print()

if __name__ == "__main__":
    asyncio.run(test_preference_parsing())