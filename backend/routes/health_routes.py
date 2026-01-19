import time
from fastapi import APIRouter

from services.llm_service import call_llm_async_with_retry

router = APIRouter()

@router.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": time.time()}

@router.get("/api/test-llm")
async def test_llm():
    """Test endpoint to verify LLM providers are working"""
    try:
        # Test OpenAI
        openai_result = None
        try:
            openai_result = await call_llm_async_with_retry("gpt-4o-mini", "Say 'OpenAI is working'", "text")
        except Exception as e:
            openai_result = f"OpenAI error: {str(e)}"
        
        # Test Anthropic
        anthropic_result = None
        try:
            anthropic_result = await call_llm_async_with_retry("claude-4-opus-20250514", "Say 'Anthropic is working'", "text")
        except Exception as e:
            anthropic_result = f"Anthropic error: {str(e)}"
        
        return {
            "openai_test": openai_result,
            "anthropic_test": anthropic_result,
            "timestamp": time.time()
        }
    except Exception as e:
        return {"error": str(e), "timestamp": time.time()}