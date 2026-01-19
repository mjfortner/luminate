#!/usr/bin/env python3
"""
Test extreme case where a single text creates many chunks.
"""

import os
import asyncio
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

async def test_extreme_single_text():
    """Test a single extremely large text that creates many chunks"""
    print("🧪 Testing Extreme Single Text Case...")
    
    from services.vector_service import generate_embeddings, _count_tokens, _chunk_text_for_embedding
    
    # Create an extremely large text (similar to real case)
    # ~48,000 tokens = ~192,000 characters
    extreme_text = "This is a very long document with complex mathematical content and formulas. " * 2500
    
    char_count = len(extreme_text)
    token_count = _count_tokens(extreme_text)
    
    print(f"   Extreme text: {char_count} chars → ~{token_count} tokens")
    
    # Check how many chunks this would create
    chunks = _chunk_text_for_embedding(extreme_text, max_tokens=6000)
    print(f"   Would create {len(chunks)} chunks")
    
    try:
        # Test embedding generation
        embeddings = generate_embeddings([extreme_text])
        
        if embeddings and len(embeddings) == 1:
            print(f"   ✅ Successfully generated embedding")
            print(f"   Embedding dimension: {len(embeddings[0])}")
            return True
        else:
            print(f"   ❌ Unexpected result")
            return False
            
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = asyncio.run(test_extreme_single_text())
    print(f"\nTest {'PASSED' if success else 'FAILED'}")