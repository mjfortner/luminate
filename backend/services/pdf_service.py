"""Hybrid PDF processing service

This service intelligently routes PDFs to the optimal processing method:
- Azure Document Intelligence for scanned/image-based PDFs (OCR needed)
- Traditional unstructured processing for clean text-based PDFs
- Automatic detection of which method to use
"""

import asyncio
from typing import Dict, Any, List, Tuple, Optional
from fastapi import UploadFile, HTTPException

from config.settings import MAX_FILES, LARGE_FILE_THRESHOLD_PAGES, LARGE_FILE_THRESHOLD_MB
from utils.pdf_analyzer import analyze_pdf_file, get_processing_recommendation, log_analysis_results
from services.mistral_ocr_service import (
    extract_text_from_pdf_with_mistral,
    is_mistral_ocr_available
)
from services.azure_document_ai_service import (
    extract_text_from_pdf_with_azure,
    is_azure_document_available
)
from services.docling_service import (
    extract_text_from_pdf_with_docling,
    is_docling_available
)

# Keep the traditional processing imports as fallback
try:
    from unstructured.partition.pdf import partition_pdf
    from unstructured.chunking.title import chunk_by_title
    UNSTRUCTURED_AVAILABLE = True
except ImportError:
    UNSTRUCTURED_AVAILABLE = False

# ---------------------------------------------------------------------------
# CORE ROUTINES
# ---------------------------------------------------------------------------

async def extract_structured_content_from_pdf(file: UploadFile, user_intent: Optional[str] = None) -> Dict[str, Any]:
    """Extract structured content from PDF using intelligent hybrid processing."""
    
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    
    # Step 1: Analyze PDF to determine optimal processing method
    print(f"[info] Analyzing {file.filename} to determine processing method...")
    analysis = await analyze_pdf_file(file)
    log_analysis_results(analysis, file.filename)
    
    # Step 2: Get processing recommendation
    method, reasoning = get_processing_recommendation(analysis)
    print(f"[info] Processing {file.filename} with method: {method} ({reasoning})")
    
    # Step 3: Check file complexity for large document optimization
    total_pages = analysis.get("total_pages", 0)
    file_size_mb = analysis.get("file_size_mb", 0)
    
    # Primary check: page count (better proxy for processing complexity)
    if total_pages > LARGE_FILE_THRESHOLD_PAGES:
        print(f"[info] Large document detected ({total_pages} pages) - routing to Mistral OCR for cost-effective performance")
        print(f"[info] Local Docling processing would be slow for documents this size (threshold: {LARGE_FILE_THRESHOLD_PAGES} pages)")
        return await _process_with_mistral_ocr(file, user_intent, analysis)
    
    # Backup check: file size (for PDFs where page count analysis failed)
    elif file_size_mb > LARGE_FILE_THRESHOLD_MB:
        print(f"[info] Large file detected ({file_size_mb:.1f}MB) - routing to Mistral OCR for cost-effective performance")
        print(f"[info] Local Docling processing would be slow for files this size (threshold: {LARGE_FILE_THRESHOLD_MB}MB)")
        return await _process_with_mistral_ocr(file, user_intent, analysis)
    
    # Step 4: Route to appropriate processing method for normal-sized files
    if method == "mistral_ocr":
        return await _process_with_mistral_ocr(file, user_intent, analysis)
    elif method == "traditional":
        # Try traditional, but fall back to Mistral OCR if it fails
        try:
            return await _process_with_traditional(file, user_intent, analysis)
        except Exception as e:
            print(f"[warn] Traditional processing failed even though analysis recommended it: {e}")
            print(f"[info] Falling back to Mistral OCR for {file.filename}")
            return await _process_with_mistral_ocr(file, user_intent, analysis)
    elif method == "hybrid":
        # Try traditional first, fallback to Mistral OCR if needed
        try:
            print(f"[info] Trying traditional processing first for {file.filename}")
            result = await _process_with_traditional(file, user_intent, analysis)
            
            # Additional quality check for hybrid mode
            text = result.get("text", "")
            if len(text.strip()) < 100:  # Very little text extracted
                print(f"[info] Traditional processing yielded little text, falling back to Mistral OCR")
                return await _process_with_mistral_ocr(file, user_intent, analysis)
            
            return result
        except Exception as e:
            print(f"[warn] Traditional processing failed or failed quality check: {e}")
            print(f"[info] Falling back to Mistral OCR for {file.filename}")
            return await _process_with_mistral_ocr(file, user_intent, analysis)
    else:
        raise HTTPException(status_code=500, detail=f"Unknown processing method: {method}")


async def _process_with_mistral_ocr(file: UploadFile, user_intent: Optional[str], analysis: Dict[str, Any]) -> Dict[str, Any]:
    """Process PDF using Mistral OCR for cost-effective text extraction"""
    
    if not is_mistral_ocr_available():
        # Fallback to Azure if Mistral not available
        print("[warn] Mistral OCR not available, falling back to Azure Document Intelligence")
        return await _process_with_azure_ocr(file, user_intent, analysis)
    
    # Reset file position before passing to Mistral
    await file.seek(0)
    result = await extract_text_from_pdf_with_mistral(file, user_intent)
    
    # Add analysis metadata
    if "metadata" in result:
        result["metadata"]["processing_pipeline"] = "mistral_ocr"
        result["metadata"]["pdf_analysis"] = analysis
    
    return result


async def _process_with_azure_ocr(file: UploadFile, user_intent: Optional[str], analysis: Dict[str, Any]) -> Dict[str, Any]:
    """Process PDF using Azure Document Intelligence OCR (fallback option)"""
    
    if not is_azure_document_available():
        # Fallback to traditional if Azure not available
        print("[warn] Azure Document Intelligence not available, falling back to traditional processing")
        return await _process_with_traditional(file, user_intent, analysis)
    
    # Reset file position before passing to Azure
    await file.seek(0)
    result = await extract_text_from_pdf_with_azure(file, user_intent)
    
    # Add analysis metadata
    if "metadata" in result:
        result["metadata"]["processing_pipeline"] = "azure_ocr"
        result["metadata"]["pdf_analysis"] = analysis
    
    return result


async def _process_with_traditional(file: UploadFile, user_intent: Optional[str], analysis: Dict[str, Any]) -> Dict[str, Any]:
    """Process PDF using Docling for semantic extraction (preferred) with unstructured fallback"""
    
    # Try Docling first for superior semantic understanding
    if is_docling_available():
        try:
            print(f"[info] Processing {file.filename} with Docling (semantic extraction)")
            # Reset file position for Docling processing
            await file.seek(0)
            result = await extract_text_from_pdf_with_docling(file, user_intent)
            
            # Add analysis metadata and processing pipeline info
            if "metadata" in result:
                result["metadata"]["processing_pipeline"] = "docling"
                result["metadata"]["pdf_analysis"] = analysis
            
            # Quality check for Docling results
            text = result.get("text", "")
            if len(text.strip()) < 100:  # Very little text extracted
                print(f"[warn] Docling processing yielded little text, falling back to unstructured")
                raise Exception("Docling quality check failed, trying fallback")
                
            print(f"[info] Docling processing completed successfully")
            return result
            
        except Exception as e:
            print(f"[warn] Docling processing failed: {e}")
            print(f"[info] Falling back to Mistral-OCR processing")
    else:
        print(f"[info] Docling not available, using Mistral-OCR processing")
    
    # Fallback to Mistral-OCR processing (much better than unstructured)
    if is_mistral_ocr_available():
        print(f"[info] Processing {file.filename} with Mistral-OCR (cloud-native fallback)")
        await file.seek(0)  # Reset file position
        return await _process_with_mistral_ocr(file, user_intent, analysis)
    
    # Secondary fallback to unstructured processing
    if not UNSTRUCTURED_AVAILABLE:
        raise HTTPException(
            status_code=500,
            detail="No PDF processing libraries available. Install docling, configure Mistral-OCR, or install unstructured."
        )
    
    # Read PDF content
    pdf_bytes = await file.read()
    safe_filename = file.filename.replace(" ", "_")
    
    # Reset file position for any subsequent reads
    await file.seek(0)
    
    try:
        print(f"[info] Processing {safe_filename} with unstructured (fallback)")
        print(f"[debug] PDF size: {len(pdf_bytes)} bytes, Analysis indicated {analysis.get('text_density', 0):.1f} chars/page")
        
        # Create a file-like object from bytes for unstructured
        import io
        pdf_file = io.BytesIO(pdf_bytes)
        
        # Use unstructured to extract elements with detailed debugging
        print(f"[debug] Calling unstructured partition_pdf with fast strategy...")
        elements = partition_pdf(
            file=pdf_file,
            strategy="fast",  # Fast strategy for text-based PDFs
            include_page_breaks=True
        )
        print(f"[debug] Unstructured returned {len(elements)} elements")
        
        # Extract text from elements
        text_content = []
        element_types = {}
        
        for i, element in enumerate(elements):
            element_type = type(element).__name__
            element_types[element_type] = element_types.get(element_type, 0) + 1
            
            if hasattr(element, 'text') and element.text.strip():
                text_content.append(element.text.strip())
                if i < 3:  # Log first few elements for debugging
                    print(f"[debug] Element {i} ({element_type}): {element.text[:100]}...")
        
        print(f"[debug] Element types found: {element_types}")
        print(f"[debug] Text elements with content: {len(text_content)}")
        
        extracted_text = "\n".join(text_content)
        print(f"[debug] Total extracted text length: {len(extracted_text)} chars")
        
        # Format text with document boundaries
        formatted_text = f"\n\n--- START OF DOCUMENT: {safe_filename} ---\n\n{extracted_text}\n\n--- END OF DOCUMENT: {safe_filename} ---\n\n"
        
        # Build metadata
        metadata = {
            "filename": safe_filename,
            "method": "traditional_unstructured_fallback",
            "total_pages": analysis.get("total_pages", 1),
            "char_count": len(extracted_text),
            "user_intent": user_intent,
            "processing_pipeline": "traditional_fallback",
            "pdf_analysis": analysis,
            "elements_count": len(elements)
        }
        
        print(f"[info] Fallback processing extracted {len(extracted_text)} chars from {safe_filename}")
        
        # Quality check: If extraction yielded very little text from a large document, it likely failed
        expected_min_chars = analysis.get("total_pages", 1) * 100  # Expect at least 100 chars/page minimum
        extraction_ratio = len(extracted_text) / expected_min_chars if expected_min_chars > 0 else 0
        
        if extraction_ratio < 0.1:  # Less than 10% of expected text
            print(f"[warn] Fallback extraction quality check failed: {len(extracted_text)} chars from {analysis.get('total_pages', 1)} pages")
            print(f"[warn] Expected minimum: {expected_min_chars} chars, got {extraction_ratio:.1%} of expected")
            print(f"[warn] This PDF likely needs OCR despite appearing to have extractable text")
            
            # This indicates the document might need OCR despite initial analysis
            raise Exception(f"Quality check failed: extracted only {len(extracted_text)} chars from {analysis.get('total_pages', 1)} pages, needs OCR")
        
        return {
            "text": formatted_text,
            "elements": elements,
            "metadata": metadata
        }
        
    except Exception as e:
        print(f"[error] All traditional PDF processing methods failed for {safe_filename}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Traditional PDF processing failed: {e}"
        )

async def extract_text_from_pdfs(files: List[UploadFile], user_intent: Optional[str] = None) -> Tuple[str, List[Dict[str, Any]]]:
    """Concurrent helper to process multiple PDF uploads using hybrid processing."""
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    if len(files) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"Too many files (max {MAX_FILES})")

    tasks = [extract_structured_content_from_pdf(f, user_intent) for f in files]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    combined_text = ""
    all_elements: List[Dict[str, Any]] = []
    processing_summary = {"docling": 0, "traditional_fallback": 0, "mistral_ocr": 0, "azure_ocr": 0, "failed": 0}

    for res in results:
        if isinstance(res, Exception):
            print(f"[warn] Sub‑task raised: {res}")
            processing_summary["failed"] += 1
            continue
        
        combined_text += res.get("text", "")
        all_elements.extend(res.get("elements", []))
        
        # Track processing methods used
        method = res.get("metadata", {}).get("processing_pipeline", "unknown")
        if method == "traditional":
            # Map old "traditional" to "docling" for backward compatibility
            method = "docling"
        elif method == "traditional_fallback":
            # Keep as is for fallback tracking
            pass
        
        if method in processing_summary:
            processing_summary[method] += 1
        elif method == "unknown":
            processing_summary["failed"] += 1

    print(f"[info] Processing summary: {processing_summary}")
    return combined_text, all_elements