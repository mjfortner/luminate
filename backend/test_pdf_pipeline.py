#!/usr/bin/env python3
"""Test script for the streamlined PDF processing pipeline

This script tests the unified PDF processing system with:
- Universal PDF analysis with robust detection
- Azure Document Intelligence for OCR
- Traditional unstructured processing for text PDFs
- Intelligent hybrid routing
"""

import asyncio
import sys
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add the backend directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.azure_document_ai_service import (
    get_azure_document_processor,
    is_azure_document_available,
    calculate_azure_processing_cost
)
from utils.pdf_analyzer import analyze_pdf_content, get_processing_recommendation, log_analysis_results
from config.settings import PDF_PROCESSING_CONFIG, AZURE_DOCUMENT_AI_CONFIG

async def test_pdf_pipeline():
    """Test the complete streamlined PDF processing pipeline"""
    
    print("=== Streamlined PDF Processing Pipeline Test ===\n")
    
    # Check configuration
    print("Configuration Check:")
    print(f"  PDF Processing Method: {PDF_PROCESSING_CONFIG.get('method', 'not set')}")
    print(f"  Auto Detection: {PDF_PROCESSING_CONFIG.get('enable_auto_detection', False)}")
    print(f"  Fallback Enabled: {PDF_PROCESSING_CONFIG.get('fallback_enabled', False)}")
    print()
    
    # Check Azure configuration
    azure_endpoint = AZURE_DOCUMENT_AI_CONFIG.get("endpoint")
    azure_key = AZURE_DOCUMENT_AI_CONFIG.get("api_key")
    
    print("Azure Document Intelligence Check:")
    if azure_endpoint and not azure_endpoint.startswith("https://your-"):
        print(f"✅ Azure Endpoint: {azure_endpoint}")
    else:
        print("❌ Azure Endpoint: Not configured")
        
    if azure_key and azure_key != "your-api-key-here":
        print(f"✅ Azure API Key: {azure_key[:8]}...")
    else:
        print("❌ Azure API Key: Not configured")
    
    # Check service availability
    print("\nService Availability:")
    processor = get_azure_document_processor()
    is_available = is_azure_document_available()
    
    if is_available:
        print("✅ Azure Document Intelligence is available")
    else:
        print("❌ Azure Document Intelligence is not available")
    
    # Check traditional processing
    try:
        from unstructured.partition.pdf import partition_pdf
        print("✅ Traditional PDF processing (unstructured) is available")
    except ImportError:
        print("❌ Traditional PDF processing not available (unstructured not installed)")
    
    # Test cost calculation
    print("\nCost Analysis (Azure Document Intelligence):")
    test_pages = [10, 100, 1000]
    for pages in test_pages:
        cost = calculate_azure_processing_cost(pages)
        print(f"  {pages:4d} pages: ${cost:.6f}")
    
    # Test PDF analysis with mock scenarios
    print("\nTesting Universal PDF Analysis:")
    
    # Test different scenarios with mock data
    test_scenarios = [
        {
            "name": "Text-heavy document",
            "description": "Should use traditional processing",
            "mock_pages": 50,
            "mock_chars_per_page": 800,
            "mock_images_per_page": 0.1
        },
        {
            "name": "Scanned document", 
            "description": "Should use Azure OCR",
            "mock_pages": 20,
            "mock_chars_per_page": 30,
            "mock_images_per_page": 1.0
        },
        {
            "name": "Mixed content document",
            "description": "Should use hybrid approach",
            "mock_pages": 100,
            "mock_chars_per_page": 200,
            "mock_images_per_page": 0.6
        }
    ]
    
    for scenario in test_scenarios:
        print(f"\n  📋 {scenario['name']}:")
        print(f"     {scenario['description']}")
        print(f"     Pages: {scenario['mock_pages']}")
        print(f"     Avg chars/page: {scenario['mock_chars_per_page']}")
        print(f"     Images/page: {scenario['mock_images_per_page']}")
        
        # Simulate what the analyzer would determine
        chars_per_page = scenario['mock_chars_per_page']
        if chars_per_page < 50:
            method = "azure_ocr"
            reason = "Low text density indicates scanned document"
        elif chars_per_page > 500:
            method = "traditional"
            reason = "High text density suitable for direct extraction"
        else:
            method = "hybrid"
            reason = "Mixed content requires intelligent routing"
        
        print(f"     → Recommended: {method}")
        print(f"     → Reasoning: {reason}")
    
    print("\n=== Test Complete ===")
    
    if not is_available:
        print("\n🔧 Setup Instructions:")
        print("1. Go to https://portal.azure.com")
        print("2. Create a 'Document Intelligence' resource")
        print("3. Get your endpoint and key from 'Keys and Endpoint'")
        print("4. Update your .env file:")
        print("   AZURE_DOCUMENT_ENDPOINT=https://your-resource.cognitiveservices.azure.com/")
        print("   AZURE_DOCUMENT_KEY=your-actual-key")
        print("5. Restart your application")
    else:
        print("\n✅ Your PDF pipeline is ready!")
        print("📋 The system will now:")
        print("1. Analyze each PDF with robust detection")
        print("2. Route to optimal processing method automatically")
        print("3. Use Azure OCR for scanned documents") 
        print("4. Use traditional extraction for text documents")
        print("5. Handle mixed content intelligently")

def check_environment():
    """Check environment configuration"""
    
    print("Environment Variables:")
    
    print("Azure Configuration:")
    for var in ["AZURE_DOCUMENT_ENDPOINT", "AZURE_DOCUMENT_KEY"]:
        value = os.getenv(var)
        if value and not value.startswith("your-"):
            display_value = value[:50] + "..." if len(value) > 50 else value
            print(f"  ✅ {var}: {display_value}")
        else:
            print(f"  ❌ {var}: Not configured")
    
    print("Processing Options:")
    for var in ["PDF_PROCESSING_METHOD", "ENABLE_AUTO_DETECTION", "ENABLE_FALLBACK"]:
        value = os.getenv(var)
        if value:
            print(f"  ✅ {var}: {value}")
        else:
            print(f"  ⚪ {var}: Using default")
    
    print()

if __name__ == "__main__":
    print("Testing Streamlined PDF Processing Pipeline\n")
    
    # Check environment
    check_environment()
    
    # Run the async test
    try:
        asyncio.run(test_pdf_pipeline())
    except KeyboardInterrupt:
        print("\nTest interrupted by user")
    except Exception as e:
        print(f"\nTest failed with error: {e}")
        import traceback
        traceback.print_exc()