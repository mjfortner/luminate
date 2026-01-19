#!/usr/bin/env python3
"""
Test the updated token limit fix with more conservative limits.
"""

import os
import asyncio
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def test_conservative_token_counting():
    """Test the conservative token counting"""
    print("🧪 Testing Conservative Token Counting...")
    
    from services.vector_service import _count_tokens
    
    # Test various text lengths
    test_cases = [
        ("Short text", 10),  # ~2 tokens
        ("This is a medium length text " * 100, 3000),  # ~750 tokens  
        ("Very long text with many words " * 1000, 30000),  # ~7500 tokens
        ("x" * 25000, 25000),  # ~6250 tokens (should trigger chunking)
    ]
    
    for text, char_count in test_cases:
        if isinstance(text, str) and len(text) > 100:
            text_preview = text[:50] + "..."
        else:
            text_preview = text
            
        tokens = _count_tokens(text if isinstance(text, str) else text[0])
        print(f"   Text: '{text_preview}' ({char_count} chars) → ~{tokens} tokens")
        
        # Check if chunking would be triggered
        if tokens > 6000:
            print(f"      ⚠️ Would trigger chunking")
    
    return True

def test_chunking_with_real_limits():
    """Test chunking with the new conservative limits"""
    print("\n🧪 Testing Chunking with Conservative Limits...")
    
    from services.vector_service import _count_tokens, _chunk_text_for_embedding
    
    # Create text that would be ~13,658 tokens with old estimation
    # With old estimation (÷3): 54,632 chars → 18,210 tokens
    # With new estimation (÷4): 54,632 chars → 13,658 tokens
    large_text = "This is a complex mathematical formula and proof. " * 1093
    
    char_count = len(large_text)
    token_count = _count_tokens(large_text)
    
    print(f"   Large text: {char_count} chars → ~{token_count} tokens")
    
    # Test chunking
    chunks = _chunk_text_for_embedding(large_text, max_tokens=6000)
    print(f"   Split into {len(chunks)} chunks")
    
    all_good = True
    for i, chunk in enumerate(chunks):
        chunk_tokens = _count_tokens(chunk)
        chunk_chars = len(chunk)
        print(f"   Chunk {i+1}: {chunk_chars} chars → ~{chunk_tokens} tokens")
        
        if chunk_tokens > 6000:
            print(f"      ❌ Chunk {i+1} exceeds limit!")
            all_good = False
    
    return all_good

async def test_real_world_scenario():
    """Test with text sizes from the actual error case"""
    print("\n🧪 Testing Real-World Error Case...")
    
    from services.vector_service import generate_embeddings, _count_tokens
    
    # Simulate the problematic case
    # The error showed text 7 had ~47,970 tokens
    # With new counting: 47,970 * 4 = 191,880 characters
    problem_text = "This represents a very long document chunk with complex content. " * 2998
    
    print(f"   Problem text size: {len(problem_text)} chars")
    print(f"   Estimated tokens: ~{_count_tokens(problem_text)}")
    
    try:
        # Test single text embedding
        embeddings = generate_embeddings([problem_text])
        
        if embeddings and len(embeddings) == 1:
            print(f"   ✅ Successfully generated embedding")
            print(f"   Embedding dimension: {len(embeddings[0])}")
            return True
        else:
            print(f"   ❌ Unexpected result")
            return False
            
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        return False

async def test_batch_with_mixed_sizes():
    """Test batch processing with mixed text sizes"""
    print("\n🧪 Testing Batch Processing with Mixed Sizes...")
    
    from services.vector_service import generate_embeddings, _count_tokens
    
    # Create a batch similar to the real case
    texts = []
    
    # Add various sized texts
    for i in range(10):
        if i == 7:  # The problematic one
            # ~47,970 tokens with new counting
            text = "Complex content " * 11992
        elif i % 3 == 0:
            # Large but not huge
            text = "Large chunk " * 1000
        else:
            # Normal sized
            text = f"Normal chunk {i} " * 100
        
        texts.append(text)
    
    # Show statistics
    total_chars = sum(len(t) for t in texts)
    total_tokens = sum(_count_tokens(t) for t in texts)
    print(f"   Total texts: {len(texts)}")
    print(f"   Total characters: {total_chars}")
    print(f"   Total estimated tokens: {total_tokens}")
    print(f"   Text 7 tokens: ~{_count_tokens(texts[7])}")
    
    try:
        embeddings = generate_embeddings(texts)
        
        if len(embeddings) == len(texts):
            print(f"   ✅ Successfully generated {len(embeddings)} embeddings")
            return True
        else:
            print(f"   ❌ Expected {len(texts)} embeddings, got {len(embeddings)}")
            return False
            
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False

async def run_comprehensive_test():
    """Run all token limit tests"""
    print("🚀 Testing Updated Token Limit Fix")
    print("=" * 60)
    
    if not os.getenv("MISTRAL_API_KEY"):
        print("⚠️  MISTRAL_API_KEY not set - some tests will use local embeddings")
    
    # Run tests
    test_results = {}
    
    try:
        test_results["token_counting"] = test_conservative_token_counting()
        test_results["chunking_limits"] = test_chunking_with_real_limits()
        test_results["real_world_case"] = await test_real_world_scenario()
        test_results["batch_mixed_sizes"] = await test_batch_with_mixed_sizes()
        
    except Exception as e:
        print(f"\n❌ Test suite failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 Test Results Summary:")
    print("-" * 30)
    
    passed_tests = sum(1 for result in test_results.values() if result)
    total_tests = len(test_results)
    
    for test_name, result in test_results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name.replace('_', ' ').title():<25} {status}")
    
    print("-" * 30)
    print(f"Overall: {passed_tests}/{total_tests} ({passed_tests/total_tests:.1%})")
    
    if passed_tests == total_tests:
        print("\n🎉 ALL TESTS PASSED! Conservative token limits are working.")
        return True
    else:
        print(f"\n⚠️  {total_tests - passed_tests} tests failed.")
        return False

if __name__ == "__main__":
    success = asyncio.run(run_comprehensive_test())
    print(f"\nTest {'PASSED' if success else 'FAILED'}")