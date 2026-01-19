#!/usr/bin/env python3
"""
Test with extreme text sizes that actually exceed Mistral's 8192 token limit.
"""

import os
import asyncio
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def test_extreme_text_chunking():
    """Test chunking with text that definitely exceeds 8192 tokens"""
    print("🧪 Testing Extreme Text Chunking...")
    
    from services.vector_service import _count_tokens, _chunk_text_for_embedding, generate_embeddings
    
    # Create a text with ~10,000 tokens (similar to the error case)
    # The error showed chunk 656 had 9854 tokens
    extreme_text = "This is a very long sentence that represents a complex mathematical concept or definition. " * 300
    extreme_text += "The regression equation y = β₀ + β₁x₁ + β₂x₂ + ... + βₙxₙ + ε represents a multiple linear regression model. " * 50
    extreme_text += "In econometrics, we often deal with complex statistical relationships and proofs. " * 100
    
    token_count = _count_tokens(extreme_text)
    print(f"   Extreme text has ~{token_count} tokens (target was ~9854)")
    
    # Test chunking
    chunks = _chunk_text_for_embedding(extreme_text, max_tokens=8000)
    print(f"   Split into {len(chunks)} chunks")
    
    for i, chunk in enumerate(chunks):
        chunk_tokens = _count_tokens(chunk)
        print(f"   Chunk {i+1}: ~{chunk_tokens} tokens, {len(chunk)} chars")
    
    # Test embedding generation with this extreme text
    print("\n   Testing embedding generation with extreme text...")
    try:
        embeddings = generate_embeddings([extreme_text])
        print(f"   ✅ Successfully generated embedding for {token_count} token text")
        print(f"   Embedding dimension: {len(embeddings[0])}")
        return True
    except Exception as e:
        print(f"   ❌ Failed to generate embedding: {e}")
        return False

def simulate_688_chunks():
    """Simulate the real-world scenario of 688 chunks"""
    print("\n🧪 Simulating Real-World Scenario (688 chunks)...")
    
    from services.vector_service import generate_embeddings, _count_tokens
    
    # Create chunks similar to real document chunks
    chunks = []
    
    # Mix of chunk sizes
    for i in range(688):
        if i == 656:  # The problematic chunk
            # Create a chunk with ~9854 tokens
            chunk = "This represents a very long chunk from a document. " * 280
            chunk += "It might contain mathematical formulas, proofs, or detailed explanations. " * 50
        elif i % 10 == 0:
            # Some large chunks
            chunk = "This is a large chunk with substantial content. " * 100
        elif i % 5 == 0:
            # Medium chunks
            chunk = "This is a medium-sized chunk. " * 50
        else:
            # Small chunks
            chunk = f"This is chunk number {i} with normal content. " * 10
        
        chunks.append(chunk)
    
    # Show statistics
    total_tokens = sum(_count_tokens(chunk) for chunk in chunks)
    print(f"   Total chunks: {len(chunks)}")
    print(f"   Total estimated tokens: {total_tokens}")
    print(f"   Chunk 656 tokens: ~{_count_tokens(chunks[656])}")
    
    # Test batch embedding generation
    print("\n   Testing batch embedding generation...")
    batch_size = 50  # Process in batches to avoid memory issues
    
    try:
        all_embeddings = []
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i+batch_size]
            print(f"   Processing batch {i//batch_size + 1}/{(len(chunks) + batch_size - 1)//batch_size}...")
            embeddings = generate_embeddings(batch)
            all_embeddings.extend(embeddings)
        
        print(f"   ✅ Successfully generated {len(all_embeddings)} embeddings")
        return True
        
    except Exception as e:
        print(f"   ❌ Failed during batch processing: {e}")
        return False

async def run_extreme_test():
    """Run extreme token limit tests"""
    print("🚀 Testing Extreme Token Limit Scenarios")
    print("=" * 60)
    
    if not os.getenv("MISTRAL_API_KEY"):
        print("⚠️  MISTRAL_API_KEY not set - test requires Mistral API")
        return False
    
    # Run tests
    test_results = {}
    
    try:
        test_results["extreme_chunking"] = test_extreme_text_chunking()
        test_results["real_world_scenario"] = simulate_688_chunks()
        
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
        print("\n🎉 ALL TESTS PASSED! System can handle extreme token limits.")
        return True
    else:
        print(f"\n⚠️  {total_tests - passed_tests} tests failed.")
        return False

if __name__ == "__main__":
    success = asyncio.run(run_extreme_test())
    print(f"\nExtreme test {'PASSED' if success else 'FAILED'}")