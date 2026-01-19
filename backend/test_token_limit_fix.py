#!/usr/bin/env python3
"""
Simple test for Mistral token limit fix.
Tests that large chunks can be processed without hitting token limits.
"""

import os
import asyncio
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def test_token_chunking():
    """Test the token chunking functionality"""
    print("🧪 Testing Token Chunking Functions...")
    
    from services.vector_service import _count_tokens, _chunk_text_for_embedding
    
    # Test text that would exceed token limits
    large_text = "This is a very long sentence. " * 500  # ~15,000 characters (~5,000 tokens)
    
    token_count = _count_tokens(large_text)
    print(f"   Large text has ~{token_count} tokens")
    
    # Test chunking
    chunks = _chunk_text_for_embedding(large_text, max_tokens=8000)
    print(f"   Split into {len(chunks)} chunks")
    
    for i, chunk in enumerate(chunks):
        chunk_tokens = _count_tokens(chunk)
        print(f"   Chunk {i+1}: ~{chunk_tokens} tokens")
        
        if chunk_tokens > 8000:
            print(f"   ❌ Chunk {i+1} still too large!")
            return False
    
    print("   ✅ All chunks within token limits")
    return True

def test_embedding_generation():
    """Test embedding generation with large texts"""
    print("\n🔮 Testing Embedding Generation with Large Texts...")
    
    from services.vector_service import generate_embeddings
    
    # Create test texts including one that exceeds token limits
    test_texts = [
        "Short text for testing.",
        "This is a moderately long text. " * 100,  # ~3,000 chars (~1,000 tokens) 
        "This is a very long text that should exceed token limits. " * 200  # ~11,600 chars (~3,800 tokens)
    ]
    
    # Show estimated token counts
    from services.vector_service import _count_tokens
    for i, text in enumerate(test_texts):
        tokens = _count_tokens(text)
        print(f"   Text {i+1}: ~{tokens} tokens")
    
    try:
        embeddings = generate_embeddings(test_texts)
        
        if len(embeddings) == len(test_texts):
            print(f"   ✅ Generated {len(embeddings)} embeddings successfully")
            
            # Check dimensions
            if embeddings and len(embeddings[0]) in [384, 1024]:
                print(f"   ✅ Embeddings have correct dimensions: {len(embeddings[0])}")
                return True
            else:
                print(f"   ❌ Wrong embedding dimensions: {len(embeddings[0]) if embeddings else 0}")
                return False
        else:
            print(f"   ❌ Expected {len(test_texts)} embeddings, got {len(embeddings)}")
            return False
            
    except Exception as e:
        print(f"   ❌ Embedding generation failed: {e}")
        return False

async def run_token_limit_test():
    """Run the token limit tests"""
    print("🚀 Testing Mistral Token Limit Fix")
    print("=" * 50)
    
    # Check prerequisites
    if not os.getenv("MISTRAL_API_KEY"):
        print("⚠️  MISTRAL_API_KEY not set - will test with local embeddings")
    
    # Run tests
    test_results = {}
    
    try:
        test_results["token_chunking"] = test_token_chunking()
        test_results["embedding_generation"] = test_embedding_generation()
        
    except Exception as e:
        print(f"\n❌ Test suite failed with error: {e}")
        return False
    
    # Summary
    print("\n" + "=" * 50)
    print("📊 Test Results Summary:")
    print("-" * 25)
    
    passed_tests = 0
    total_tests = len(test_results)
    
    for test_name, result in test_results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name.replace('_', ' ').title():<20} {status}")
        if result:
            passed_tests += 1
    
    print("-" * 25)
    print(f"Overall: {passed_tests}/{total_tests} ({passed_tests/total_tests:.1%})")
    
    if passed_tests == total_tests:
        print("\n🎉 ALL TESTS PASSED! Token limit fix is working.")
        return True
    else:
        print(f"\n⚠️  {total_tests - passed_tests} tests failed.")
        return False

if __name__ == "__main__":
    success = asyncio.run(run_token_limit_test())
    print(f"\nTest {'PASSED' if success else 'FAILED'}")