#!/usr/bin/env python3
"""
Test script for LLM-based preference element extraction
"""
import asyncio
import sys
import os

# Add backend to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.generalized_preferences import (
    parse_natural_language_preferences, 
    DocumentProfile, 
    PreferenceMatcher
)

async def test_llm_preference_extraction():
    """Test the LLM-based element extraction for novel preference types"""
    
    # Create a document profile with sample text for analysis
    sample_text = """
    Advanced Physics Course - Spring 2023
    
    Written by Dr. Sarah Chen and Prof. Michael Rodriguez
    Published by Stanford University Press
    
    Chapter 1: Introduction to Quantum Mechanics
    This chapter provides step-by-step explanations of fundamental quantum concepts.
    
    Visual Learning Section:
    - Figure 1.1: Wave-particle duality diagram
    - Interactive simulation of electron behavior
    - Graphical representation of probability distributions
    
    Chapter 2: Mathematical Foundations  
    Advanced mathematical concepts including:
    - Complex differential equations
    - Sophisticated matrix operations
    - Theoretical proofs and derivations
    
    Recent Research (2023):
    Latest developments in quantum computing applications.
    
    Practice Problems:
    Step-by-step solutions for practical applications.
    """
    
    profile = DocumentProfile(
        structural_elements=[
            {'title': 'Chapter 1', 'type': 'chapter', 'confidence': 0.9},
            {'title': 'Chapter 2', 'type': 'chapter', 'confidence': 0.9}
        ],
        content_types=[
            {'type': 'mathematical', 'confidence': 0.8},
            {'type': 'theoretical', 'confidence': 0.9}
        ],
        topics=[
            {'domain': 'physics', 'confidence': 0.9},
            {'domain': 'quantum_mechanics', 'confidence': 0.8}
        ],
        difficulty_indicators=[
            {'level': 'advanced', 'confidence': 0.8}
        ],
        learning_approaches=[
            {'approach': 'analysis', 'confidence': 0.7}
        ],
        metadata={
            'publication_date': '2023',
            'author': 'Dr. Sarah Chen, Prof. Michael Rodriguez'
        },
        custom_attributes={}
    )
    
    # Add source text for LLM analysis
    profile.source_text = sample_text
    
    # Test cases with novel preference types
    test_cases = [
        "prefer recent content from 2023",        # temporal preference
        "focus on visual learning materials",     # learning_style preference  
        "avoid content from certain authors",     # author preference
        "prefer step-by-step explanations",      # learning_style preference
    ]
    
    print("🧪 Testing LLM-based preference element extraction...\n")
    
    analyzer = PreferenceMatcher()
    
    for i, test_input in enumerate(test_cases, 1):
        print(f"Test {i}: '{test_input}'")
        try:
            # Parse the preference
            preferences = await parse_natural_language_preferences(test_input, profile)
            
            if not preferences:
                print("  ❌ No preferences parsed")
                continue
            
            # Check all parsed preferences for novel types
            for j, pref in enumerate(preferences):
                print(f"  ✓ Preference {j+1}: {pref.preference_type}")
                print(f"    Target values: {pref.target_values}")
                
                # Test LLM element extraction for novel types
                if pref.preference_type not in ['content_type', 'topic', 'difficulty', 'source', 'document_type']:
                    print(f"  🤖 Testing LLM extraction for novel type: {pref.preference_type}")
                    
                    # Test the element extraction directly
                    elements = await analyzer._extract_elements_with_llm(
                        profile, pref.preference_type, pref.target_values
                    )
                    
                    print(f"  📊 LLM extracted {len(elements)} elements:")
                    for elem in elements[:3]:  # Show first 3
                        print(f"    - {elem['title']} (confidence: {elem['confidence']:.2f})")
                        print(f"      {elem['description'][:100]}...")
                else:
                    print(f"  ℹ️  Known preference type - will use existing logic")
                
        except Exception as e:
            print(f"  ❌ Error: {e}")
        
        print()

if __name__ == "__main__":
    asyncio.run(test_llm_preference_extraction())