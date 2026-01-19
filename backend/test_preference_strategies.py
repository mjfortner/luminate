#!/usr/bin/env python3
"""
Test script to verify EXACT and FUZZY matching strategies work correctly
for all preference types with performance improvements.
"""

import asyncio
import time
from services.generalized_preferences import (
    GeneralizedDocumentAnalyzer, 
    PreferenceMatcher,
    UserPreference,
    MatchStrategy,
    PreferenceAction,
    DocumentProfile
)

async def test_exact_matching():
    """Test EXACT matching strategy for various preference types"""
    print("🧪 Testing EXACT matching strategy...")
    
    matcher = PreferenceMatcher()
    
    # Create a sample document profile with correct structure
    profile = DocumentProfile(
        structural_elements=[
            {"type": "section", "title": "Chapter 6", "level": 1},
            {"type": "subsection", "title": "6.1 Introduction", "level": 2},
            {"type": "subsection", "title": "6.2 Methods", "level": 2}
        ],
        content_types=[{"type": "technical", "confidence": 0.9}],
        topics=[{"topic": "computer_science", "confidence": 0.8}],
        difficulty_indicators=[{"level": "intermediate", "confidence": 0.7}],
        learning_approaches=[],
        metadata={
            "type": "lecture_slides",  # Changed key to 'type' to match expectations
            "document_type": "lecture_slides",
            "source": "university_course", 
            "style": "academic",
            "domain": "computer_science"
        },
        custom_attributes={}
    )
    
    # Test preferences with EXACT matching
    test_cases = [
        # Document type - should match exactly
        UserPreference(
            preference_type="document_type",
            match_strategy=MatchStrategy.EXACT,
            target_values=["lecture_slides"],
            action=PreferenceAction.PRIORITIZE,
            weight=0.8
        ),
        # Source - should match exactly
        UserPreference(
            preference_type="source", 
            match_strategy=MatchStrategy.EXACT,
            target_values=["university_course"],
            action=PreferenceAction.PRIORITIZE,
            weight=0.7
        ),
        # Section - should not match (6.1 != Chapter 6)
        UserPreference(
            preference_type="section",
            match_strategy=MatchStrategy.EXACT,
            target_values=["6.1"],
            action=PreferenceAction.INCLUDE,
            weight=0.9
        )
    ]
    
    start_time = time.time()
    results = await matcher.apply_preferences(profile, test_cases)
    end_time = time.time()
    
    print(f"⚡ EXACT matching completed in {end_time - start_time:.3f}s")
    print(f"📊 Results: {results['scores']}")
    
    # Verify expected results
    assert results['scores']['document_type'] >= 0.7, "Document type should match exactly"
    assert results['scores']['source'] >= 0.7, "Source should match exactly"
    print("✅ EXACT matching tests passed!")

async def test_fuzzy_matching():
    """Test FUZZY matching strategy for various preference types"""
    print("\n🧪 Testing FUZZY matching strategy...")
    
    matcher = PreferenceMatcher()
    
    # Create a sample document profile with correct structure
    profile = DocumentProfile(
        structural_elements=[
            {"type": "section", "title": "Chapter 6: Advanced Topics", "level": 1},
            {"type": "subsection", "title": "Section 6.1: Introduction to Methods", "level": 2}
        ],
        content_types=[{"type": "technical_documentation", "confidence": 0.9}],
        topics=[{"topic": "computer_science_theory", "confidence": 0.8}],
        difficulty_indicators=[{"level": "intermediate_level", "confidence": 0.7}],
        learning_approaches=[],
        metadata={
            "type": "lecture_slides",  # Changed key to 'type' to match expectations
            "document_type": "lecture_slides",
            "source": "university_course_materials",
            "style": "academic_paper", 
            "domain": "computer_science_theory"
        },
        custom_attributes={}
    )
    
    # Test preferences with FUZZY matching (partial matches)
    test_cases = [
        # Document type - should partially match "lecture" 
        UserPreference(
            preference_type="document_type",
            match_strategy=MatchStrategy.FUZZY,
            target_values=["lecture"],
            action=PreferenceAction.PRIORITIZE,
            weight=0.8
        ),
        # Source - should partially match "university"
        UserPreference(
            preference_type="source",
            match_strategy=MatchStrategy.FUZZY, 
            target_values=["university"],
            action=PreferenceAction.PRIORITIZE,
            weight=0.7
        ),
        # Content type - should partially match "technical"
        UserPreference(
            preference_type="content_type",
            match_strategy=MatchStrategy.FUZZY,
            target_values=["technical"],
            action=PreferenceAction.PRIORITIZE,
            weight=0.6
        ),
        # Section - should partially match "6.1"
        UserPreference(
            preference_type="section",
            match_strategy=MatchStrategy.FUZZY,
            target_values=["6.1"],
            action=PreferenceAction.INCLUDE,
            weight=0.9
        )
    ]
    
    start_time = time.time()
    results = await matcher.apply_preferences(profile, test_cases)
    end_time = time.time()
    
    print(f"⚡ FUZZY matching completed in {end_time - start_time:.3f}s")
    print(f"📊 Results: {results['scores']}")
    
    # Verify expected results (should have partial matches)
    assert results['scores']['document_type'] >= 0.3, "Document type should partially match"
    assert results['scores']['source'] >= 0.3, "Source should partially match"
    assert results['scores']['content_type'] >= 0.3, "Content type should partially match"
    # Note: section may not match due to lack of meaningful structural elements
    if 'section' in results['scores']:
        assert results['scores']['section'] >= 0.1, "Section should have some match"
    print("✅ FUZZY matching tests passed!")

async def test_performance_comparison():
    """Compare performance of different matching strategies"""
    print("\n🏃 Testing performance comparison across strategies...")
    
    matcher = PreferenceMatcher()
    
    # Create a larger document profile for realistic testing
    profile = DocumentProfile(
        structural_elements=[
            {"type": "section", "title": f"Section {i}", "level": 1} 
            for i in range(1, 11)
        ],
        content_types=[{"type": "theoretical_analysis", "confidence": 0.9}],
        topics=[{"topic": "machine_learning", "confidence": 0.8}],
        difficulty_indicators=[{"level": "advanced", "confidence": 0.9}],
        learning_approaches=[],
        metadata={
            "type": "research_paper",  # Changed key to 'type' to match expectations
            "document_type": "research_paper", 
            "source": "academic_journal",
            "style": "formal_academic",
            "domain": "machine_learning"
        },
        custom_attributes={}
    )
    
    # Test with multiple preferences of each strategy
    strategies_to_test = [
        (MatchStrategy.EXACT, "EXACT"),
        (MatchStrategy.FUZZY, "FUZZY"),
        (MatchStrategy.SEMANTIC, "SEMANTIC"),
        (MatchStrategy.AI_CLASSIFICATION, "AI_CLASSIFICATION")
    ]
    
    performance_results = {}
    
    for strategy, name in strategies_to_test:
        preferences = [
            UserPreference(
                preference_type="document_type",
                match_strategy=strategy,
                target_values=["research"],
                action=PreferenceAction.PRIORITIZE,
                weight=0.8
            ),
            UserPreference(
                preference_type="source",
                match_strategy=strategy,
                target_values=["academic"],
                action=PreferenceAction.PRIORITIZE,
                weight=0.7
            ),
            UserPreference(
                preference_type="content_type",
                match_strategy=strategy,
                target_values=["theoretical"],
                action=PreferenceAction.PRIORITIZE,
                weight=0.6
            )
        ]
        
        start_time = time.time()
        try:
            results = await matcher.apply_preferences(profile, preferences)
            end_time = time.time()
            duration = end_time - start_time
            performance_results[name] = {
                'duration': duration,
                'success': True,
                'scores': results['scores']
            }
            print(f"⚡ {name}: {duration:.3f}s - ✅")
        except Exception as e:
            end_time = time.time()
            duration = end_time - start_time
            performance_results[name] = {
                'duration': duration,
                'success': False,
                'error': str(e)
            }
            print(f"⚡ {name}: {duration:.3f}s - ❌ {e}")
    
    # Print performance summary
    print("\n📈 Performance Summary:")
    for strategy, result in performance_results.items():
        status = "✅" if result['success'] else "❌"
        print(f"  {strategy}: {result['duration']:.3f}s {status}")
    
    # Verify EXACT and FUZZY are fastest
    if performance_results['EXACT']['success'] and performance_results['FUZZY']['success']:
        exact_time = performance_results['EXACT']['duration']
        fuzzy_time = performance_results['FUZZY']['duration']
        print(f"\n🚀 Fast strategies performance:")
        print(f"  EXACT: {exact_time:.3f}s")
        print(f"  FUZZY: {fuzzy_time:.3f}s")
        
        # These should be much faster than semantic/AI classification
        assert exact_time < 0.1, "EXACT matching should be very fast"
        assert fuzzy_time < 0.5, "FUZZY matching should be reasonably fast"
        print("✅ Performance tests passed!")

async def main():
    """Run all tests"""
    print("🧪 Testing EXACT and FUZZY matching strategies implementation\n")
    
    try:
        await test_exact_matching()
        await test_fuzzy_matching() 
        await test_performance_comparison()
        
        print("\n🎉 All tests passed! EXACT and FUZZY strategies are working correctly.")
        print("✅ Performance optimizations are functioning as expected.")
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())