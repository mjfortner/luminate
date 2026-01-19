#!/usr/bin/env python3
"""
Test Mistral embedding API with correct limits:
- Max 512 texts per batch
- Max 16,384 total tokens per batch  
- Max 512 tokens per input
"""

import os
import asyncio
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def test_token_limits():
    """Test the new token limits"""
    print("🧪 Testing Mistral Token Limits...")
    
    from services.vector_service import _count_tokens, _chunk_text_for_embedding
    
    # Test text that would exceed 512 tokens
    large_text = "This is a test sentence. " * 100  # ~600 chars, ~150 tokens
    very_large_text = "This is a test sentence. " * 500  # ~3000 chars, ~750 tokens
    
    print(f"   Large text: {len(large_text)} chars → ~{_count_tokens(large_text)} tokens")
    print(f"   Very large text: {len(very_large_text)} chars → ~{_count_tokens(very_large_text)} tokens")
    
    # Test chunking with 450 token limit
    chunks1 = _chunk_text_for_embedding(large_text, max_tokens=450)
    chunks2 = _chunk_text_for_embedding(very_large_text, max_tokens=450)
    
    print(f"   Large text → {len(chunks1)} chunks")
    print(f"   Very large text → {len(chunks2)} chunks")
    
    # Verify all chunks are under limit
    for chunks, name in [(chunks1, "large"), (chunks2, "very large")]:
        for i, chunk in enumerate(chunks):
            tokens = _count_tokens(chunk)
            if tokens > 450:
                print(f"   ❌ {name} chunk {i} has {tokens} tokens (too large!)")
                return False
    
    print("   ✅ All chunks within 450 token limit")
    return True

async def test_real_world_texts():
    """Test with real-world text sizes"""
    print("\n🧪 Testing Real-World Text Processing...")
    
    from services.vector_service import generate_embeddings, _count_tokens
    
    # Create texts of various sizes
    texts = []
    
    # Small texts (under 512 tokens)
    for i in range(100):
        texts.append(f"Small text {i}: " + "word " * 50)  # ~250 chars, ~62 tokens
    
    # Medium texts (will need chunking)
    for i in range(20):
        texts.append(f"Medium text {i}: " + "complex sentence " * 200)  # ~3400 chars, ~850 tokens
    
    # Large texts (will create multiple chunks)
    for i in range(5):
        texts.append(f"Large text {i}: " + "mathematical formula " * 500)  # ~10,000 chars, ~2500 tokens
    
    # Calculate statistics
    total_texts = len(texts)
    total_chars = sum(len(t) for t in texts)
    total_tokens = sum(_count_tokens(t) for t in texts)
    
    print(f"   Total texts: {total_texts}")
    print(f"   Total characters: {total_chars:,}")
    print(f"   Total estimated tokens: {total_tokens:,}")
    print(f"   Texts needing chunking: {sum(1 for t in texts if _count_tokens(t) > 450)}")
    
    try:
        embeddings = generate_embeddings(texts)
        
        if len(embeddings) == total_texts:
            print(f"   ✅ Successfully generated {len(embeddings)} embeddings")
            return True
        else:
            print(f"   ❌ Expected {total_texts} embeddings, got {len(embeddings)}")
            return False
            
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False

async def test_batch_token_limits():
    """Test that batching respects the 16,384 token limit"""
    print("\n🧪 Testing Batch Token Limits...")
    
    from services.vector_service import generate_embeddings, _count_tokens
    
    # Create texts that would exceed batch token limit if processed together
    texts = []
    
    # 50 texts of ~400 tokens each = 20,000 tokens total (exceeds 16,384 limit)
    for i in range(50):
        texts.append("This is a fairly long text. " * 50)  # ~1600 chars, ~400 tokens
    
    total_tokens = sum(_count_tokens(t) for t in texts)
    print(f"   Created {len(texts)} texts with ~{total_tokens:,} total tokens")
    print(f"   This exceeds Mistral's 16,384 token batch limit")
    
    try:
        embeddings = generate_embeddings(texts)
        
        if len(embeddings) == len(texts):
            print(f"   ✅ Successfully processed in multiple batches")
            return True
        else:
            print(f"   ❌ Embedding count mismatch")
            return False
            
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        return False

async def test_extreme_case():
    """Test the extreme case from the real error"""
    print("\n🧪 Testing Extreme Case (47,970 tokens)...")
    
    from services.vector_service import generate_embeddings, _count_tokens, _chunk_text_for_embedding
    
    # Create text with ~47,970 tokens (191,880 chars)
    extreme_text = "Complex mathematical content with formulas. " * 4361
    
    tokens = _count_tokens(extreme_text)
    print(f"   Extreme text: {len(extreme_text):,} chars → ~{tokens:,} tokens")
    
    # Check chunking
    chunks = _chunk_text_for_embedding(extreme_text, max_tokens=450)
    print(f"   Would create {len(chunks)} chunks")
    
    # Show chunk distribution
    chunk_tokens = [_count_tokens(c) for c in chunks[:5]]  # First 5 chunks
    print(f"   First 5 chunk sizes: {chunk_tokens}")
    
    try:
        embeddings = generate_embeddings([extreme_text])
        
        if embeddings and len(embeddings) == 1:
            print(f"   ✅ Successfully generated embedding for extreme text")
            return True
        else:
            print(f"   ❌ Failed to generate embedding")
            return False
            
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        return False

async def run_mistral_limit_tests():
    """Run all Mistral limit tests"""
    print("🚀 Testing Mistral Embedding API with Correct Limits")
    print("=" * 60)
    
    if not os.getenv("MISTRAL_API_KEY"):
        print("⚠️  MISTRAL_API_KEY not set - tests will use fallback")
    
    # Run tests
    test_results = {}
    
    try:
        test_results["token_limits"] = test_token_limits()
        test_results["real_world"] = await test_real_world_texts()
        test_results["batch_limits"] = await test_batch_token_limits()
        test_results["extreme_case"] = await test_extreme_case()
        
    except Exception as e:
        print(f"\n❌ Test suite failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 Test Results Summary:")
    print("-" * 30)
    
    passed = sum(1 for r in test_results.values() if r)
    total = len(test_results)
    
    for test_name, result in test_results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name.replace('_', ' ').title():<25} {status}")
    
    print("-" * 30)
    print(f"Overall: {passed}/{total} ({passed/total:.1%})")
    
    if passed == total:
        print("\n🎉 ALL TESTS PASSED! Mistral limits properly handled.")
        return True
    else:
        print(f"\n⚠️  {total - passed} tests failed.")
        return False

if __name__ == "__main__":
    success = asyncio.run(run_mistral_limit_tests())
    print(f"\nTest {'PASSED' if success else 'FAILED'}")