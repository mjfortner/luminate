import os
from typing import Dict, Any
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Model Configuration for optimal quality/cost balance
MODEL_CONFIG = {
    # Structure generation: Keep Gemini 2.5 Pro for large documents, add GPT-4.1 as smart fallback
    "structure_generation": "gemini-2.5-pro",  # First choice: 1M+ context, handles large docs well
    "structure_fallback_1": "gpt-4.1",  # NEW: Better instruction following for JSON schemas, 60% cheaper output
    "structure_fallback_2": "claude-4-sonnet-20250514",  # Third choice: fast and reliable
    "structure_fallback_3": "gpt-4o",  # Final fallback: reliable but more expensive
    
    # Content generation (optimized for section-level batch):
    "content_generation": "claude-4-sonnet-20250514",  # NEW: Quality
    "content_fallback_1": "gpt-4.1",  # Fallback: proven quality for educational content
    "content_fallback_2": "gpt-4.1-mini",  # Cost-efficient fallback
    
    # Specialized tasks
    "quiz_generation": "gpt-4.1-mini",  # NEW: Better than gpt-4o-mini, good for structured tasks
    "classification_tasks": "gpt-4.1-nano",  # NEW: Ultra-efficient for simple classification
    "emergency_fallback": "gpt-3.5-turbo",  # Last resort if rate limited
    "document_analysis": "gemini-2.5-pro",  # NEW: Better than GPT-4.1, 33% cheaper than Claude-4-Sonnet
}

# Provider configuration for multi-model support
PROVIDER_CONFIG = {
    "openai": {
        "api_key": os.getenv("OPENAI_API_KEY"),
        "base_url": "https://api.openai.com/v1"
    },
    "anthropic": {
        "api_key": os.getenv("ANTHROPIC_API_KEY"),
        "base_url": "https://api.anthropic.com"
    },
    "google": {
        "api_key": os.getenv("GOOGLE_API_KEY"),
        "base_url": "https://generativelanguage.googleapis.com"
    }
}

# Model to provider mapping
MODEL_PROVIDER_MAP = {
    # OpenAI models
    "gpt-4o": "openai",
    "gpt-4o-mini": "openai", 
    "gpt-4": "openai",
    "gpt-3.5-turbo": "openai",
    "gpt-4.1": "openai",
    "gpt-4.1-mini": "openai",
    "gpt-4.1-nano": "openai",
    "o3": "openai",
    "o4-mini": "openai",
    
    # Anthropic models
    "claude-3-5-sonnet-20241022": "anthropic",
    "claude-3-5-opus-20240229": "anthropic",
    "claude-3-5-haiku-20240307": "anthropic",
    "claude-4-opus-20250514": "anthropic",
    "claude-4-sonnet-20250514": "anthropic",
    
    # xAI models
    "grok-4": "xai",
    
    # Google models
    "gemini-1.5-pro": "google",
    "gemini-1.5-flash": "google",
    "gemini-2.5-pro": "google",
    "gemini-2.5-flash": "google",
    "gemini-2.5-flash-lite": "google",
}

# File storage configuration
COURSES_FILE = "courses.json"
USER_PROGRESS_FILE = "user_progress.json"

# Security limits
MAX_FILES = 20
MAX_FILE_SIZE = 250 * 1024 * 1024  # 250MB per file
MAX_PAGES = 200

# Processing optimization thresholds
LARGE_FILE_THRESHOLD_PAGES = int(os.getenv("LARGE_FILE_THRESHOLD_PAGES", "100"))  # Files with more pages go directly to Azure
LARGE_FILE_THRESHOLD_MB = int(os.getenv("LARGE_FILE_THRESHOLD_MB", "50"))  # Backup threshold for files without page info

# Rate limiting configuration
RATE_LIMIT_CONFIG = {
    "min_interval": 0.1,  # Minimum 100ms between requests
    "ttl": 600,  # 10 minutes TTL for progress tracking
}

# CORS settings - updated for Cloud Run deployment
def get_cors_origins():
    """Get CORS origins from environment variables and defaults"""
    origins = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:3002",
        "http://localhost:8000",
        "https://byndr.ai",
        "https://learnluminate.com",
        "https://luminate-frontend-yi44fabnia-uc.a.run.app"
    ]
    
    # Add frontend URL from environment (set during deployment)
    frontend_url = os.getenv("FRONTEND_URL")
    if frontend_url:
        origins.append(frontend_url)
        print(f"✅ Added FRONTEND_URL to CORS origins: {frontend_url}")
    
    # Add direct GCP frontend URL as backup when custom domain is down
    gcp_frontend_url = os.getenv("GCP_FRONTEND_URL")  
    if gcp_frontend_url:
        origins.append(gcp_frontend_url)
        print(f"✅ Added GCP_FRONTEND_URL to CORS origins: {gcp_frontend_url}")
    
    # Add backend URL from environment (for same-origin requests)
    backend_url = os.getenv("BACKEND_URL")
    if backend_url:
        origins.append(backend_url)
        print(f"✅ Added BACKEND_URL to CORS origins: {backend_url}")
    
    return origins

CORS_ORIGINS = get_cors_origins()

# Azure Document Intelligence configuration
AZURE_DOCUMENT_AI_CONFIG = {
    "endpoint": os.getenv("AZURE_DOCUMENT_ENDPOINT"),
    "api_key": os.getenv("AZURE_DOCUMENT_KEY"),
    "enabled": bool(os.getenv("AZURE_DOCUMENT_ENABLED", "true").lower() == "true"),
}

# PDF Processing configuration
PDF_PROCESSING_CONFIG = {
    "method": os.getenv("PDF_PROCESSING_METHOD", "hybrid"),  # "hybrid", "azure_ocr", "traditional"
    "enable_auto_detection": bool(os.getenv("ENABLE_AUTO_DETECTION", "true").lower() == "true"),
    "fallback_enabled": bool(os.getenv("ENABLE_FALLBACK", "true").lower() == "true"),
}

def get_provider_for_model(model: str) -> str:
    """Determine which provider to use for a given model"""
    return MODEL_PROVIDER_MAP.get(model, "openai")  # Default to OpenAI if unknown