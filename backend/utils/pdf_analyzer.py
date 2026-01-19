"""Universal PDF Analysis for intelligent processing method selection

This module provides a single, robust PDF analyzer that intelligently determines
the optimal processing method (OCR vs traditional) using comprehensive analysis.
"""

import fitz  # PyMuPDF
import numpy as np
from typing import Dict, Any, List, Optional, Tuple
from fastapi import UploadFile


def analyze_pdf_content(pdf_bytes: bytes) -> Dict[str, Any]:
    """
    Universal PDF analyzer with intelligent sampling and robust detection
    
    Args:
        pdf_bytes: Raw PDF file bytes
        
    Returns:
        Analysis results with processing recommendations
    """
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)
        
        if total_pages == 0:
            doc.close()
            return _empty_pdf_result()
        
        # Smart sampling strategy based on document size
        pages_to_analyze = _get_smart_sample(total_pages)
        
        # Analyze each sampled page
        page_results = []
        for page_num in pages_to_analyze:
            result = _analyze_page(doc, page_num)
            page_results.append(result)
        
        # Check for high variance and extend sampling if needed
        if _needs_more_samples(page_results, total_pages):
            additional_pages = _get_additional_samples(total_pages, pages_to_analyze)
            for page_num in additional_pages:
                result = _analyze_page(doc, page_num)
                page_results.append(result)
        
        doc.close()
        
        # Aggregate results and make recommendation
        return _aggregate_analysis(page_results, total_pages)
        
    except Exception as e:
        print(f"[error] PDF analysis failed: {e}")
        return _error_result(str(e))


def _analyze_page(doc: fitz.Document, page_num: int) -> Dict[str, Any]:
    """Analyze a single page for text/image content"""
    page = doc[page_num]
    
    # Basic text extraction
    text = page.get_text().strip()
    char_count = len(text)
    word_count = len(text.split()) if text else 0
    
    # Calculate text coverage using text blocks
    page_rect = page.rect
    page_area = page_rect.width * page_rect.height
    
    text_area = 0
    has_structure = False
    
    # Analyze text blocks for coverage and structure
    try:
        textpage = page.get_textpage()
        text_dict = textpage.extractDICT()
        
        for block in text_dict.get("blocks", []):
            if block.get("type") == 0:  # Text block
                bbox = block["bbox"]
                text_area += (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
                
                # Check for structural elements
                if any(keyword in text.lower() for keyword in 
                      ["chapter", "section", "table", "figure", "page"]):
                    has_structure = True
    except:
        # Fallback if text extraction fails
        pass
    
    text_coverage = text_area / page_area if page_area > 0 else 0
    
    # Analyze images
    images = page.get_images()
    image_count = len(images)
    max_image_coverage = 0
    
    for img_info in images:
        try:
            img_rects = page.get_image_rects(img_info[0])
            for rect in img_rects:
                img_area = rect.width * rect.height
                coverage = img_area / page_area if page_area > 0 else 0
                max_image_coverage = max(max_image_coverage, coverage)
        except:
            continue
    
    # Check for interactive elements
    has_forms = page.first_widget is not None
    has_links = len(page.get_links()) > 0
    
    # Determine if this page needs OCR
    needs_ocr = _page_needs_ocr(
        char_count, word_count, text_coverage, 
        image_count, max_image_coverage, has_structure
    )
    
    return {
        "page_num": page_num,
        "text_chars": char_count,
        "word_count": word_count,
        "text_coverage": text_coverage,
        "image_count": image_count,
        "max_image_coverage": max_image_coverage,
        "has_structure": has_structure,
        "has_forms": has_forms,
        "has_links": has_links,
        "needs_ocr": needs_ocr
    }


def _page_needs_ocr(chars: int, words: int, text_coverage: float,
                   images: int, max_img_coverage: float, has_structure: bool) -> bool:
    """Determine if a page needs OCR based on content analysis"""
    
    # Clear indicators for OCR need
    if chars < 50:  # Almost no text
        return True
    
    if max_img_coverage > 0.8 and chars < 200:  # Large image with little text
        return True
    
    if words < 10:  # Very few words
        return True
    
    # Be more conservative: if text coverage is low, extraction might fail
    if text_coverage < 0.03:  # Very low text coverage (was 0.02)
        return True
    
    # Clear indicators for traditional processing (raised thresholds)
    if chars > 1000 and text_coverage > 0.15 and has_structure:  # Rich text with structure
        return False
    
    if words > 200 and text_coverage > 0.08:  # Good amount of text with coverage
        return False
    
    # For borderline cases, lean toward OCR for reliability
    # This catches cases where PyMuPDF can read text but unstructured fails
    if chars < 300 or text_coverage < 0.05:
        return True
    
    return False  # Default to traditional only if we're confident


def _get_smart_sample(total_pages: int) -> List[int]:
    """Get intelligent page sampling based on document size"""
    
    if total_pages <= 10:
        # Small doc: analyze all pages
        return list(range(total_pages))
    
    elif total_pages <= 50:
        # Medium doc: every 3rd page plus boundaries
        samples = list(range(0, total_pages, 3))
        samples.extend([0, total_pages - 1])  # Ensure first/last
        return sorted(set(samples))
    
    elif total_pages <= 200:
        # Large doc: strategic sampling
        samples = []
        samples.extend(range(5))  # First 5 pages
        samples.extend(range(total_pages - 5, total_pages))  # Last 5 pages
        
        # Sample middle
        middle = total_pages // 2
        samples.extend(range(middle - 2, middle + 3))
        
        # Additional samples every ~20 pages
        samples.extend(range(10, total_pages - 10, 20))
        
        return sorted(set(samples))
    
    else:
        # Very large doc: minimal but comprehensive sampling
        samples = []
        samples.extend(range(10))  # First 10 pages
        samples.extend(range(total_pages - 10, total_pages))  # Last 10 pages
        
        # Sample throughout middle
        step = max(50, total_pages // 20)  # At least every 50 pages
        samples.extend(range(10, total_pages - 10, step))
        
        return sorted(set(samples))


def _needs_more_samples(results: List[Dict], total_pages: int) -> bool:
    """Check if we need additional samples due to inconsistent results"""
    
    if len(results) >= total_pages * 0.3:  # Already sampled enough
        return False
    
    ocr_needs = [r["needs_ocr"] for r in results]
    ocr_ratio = sum(ocr_needs) / len(ocr_needs) if ocr_needs else 0
    
    # High variance in OCR needs suggests mixed content
    return 0.2 < ocr_ratio < 0.8


def _get_additional_samples(total_pages: int, existing: List[int]) -> List[int]:
    """Get additional samples to fill gaps"""
    existing_set = set(existing)
    additional = []
    
    # Fill large gaps
    sorted_existing = sorted(existing)
    for i in range(len(sorted_existing) - 1):
        gap = sorted_existing[i + 1] - sorted_existing[i]
        if gap > 15:  # Large gap
            mid = (sorted_existing[i] + sorted_existing[i + 1]) // 2
            if mid not in existing_set:
                additional.append(mid)
    
    # Add random samples if needed
    if len(additional) < 10:
        remaining = set(range(total_pages)) - existing_set - set(additional)
        if remaining:
            import random
            count = min(10 - len(additional), len(remaining))
            additional.extend(random.sample(list(remaining), count))
    
    return additional


def _aggregate_analysis(results: List[Dict], total_pages: int) -> Dict[str, Any]:
    """Aggregate page results into document-level analysis"""
    
    if not results:
        return _empty_pdf_result()
    
    # Calculate aggregate metrics
    total_chars = sum(r["text_chars"] for r in results)
    total_words = sum(r["word_count"] for r in results)
    total_images = sum(r["image_count"] for r in results)
    
    pages_with_text = sum(1 for r in results if r["text_chars"] > 20)
    pages_with_images = sum(1 for r in results if r["image_count"] > 0)
    pages_needing_ocr = sum(1 for r in results if r["needs_ocr"])
    
    # Ratios and averages
    sampled_count = len(results)
    avg_chars = total_chars / sampled_count
    text_page_ratio = pages_with_text / sampled_count
    image_page_ratio = pages_with_images / sampled_count
    ocr_ratio = pages_needing_ocr / sampled_count
    
    # Overall decision
    needs_ocr = ocr_ratio > 0.5
    
    # Determine confidence and reasoning
    if needs_ocr:
        if ocr_ratio > 0.8:
            confidence = "high"
            reason = f"Scanned document: {ocr_ratio:.0%} of pages need OCR"
        else:
            confidence = "medium"
            reason = f"Mixed content: {ocr_ratio:.0%} of pages need OCR"
    else:
        if text_page_ratio > 0.8 and avg_chars > 300:
            confidence = "high"
            reason = f"Text document: {avg_chars:.0f} chars/page with good coverage"
        else:
            confidence = "medium"
            reason = f"Mostly extractable text: {avg_chars:.0f} chars/page"
    
    return {
        "total_pages": total_pages,
        "sample_pages": sampled_count,
        "text_chars": total_chars,
        "text_density": round(avg_chars, 1),
        "text_page_ratio": round(text_page_ratio, 2),
        "image_count": total_images,
        "image_page_ratio": round(image_page_ratio, 2),
        "pages_with_text": pages_with_text,
        "pages_with_images": pages_with_images,
        "needs_ocr": needs_ocr,
        "recommended_method": "ocr" if needs_ocr else "traditional",
        "confidence": confidence,
        "reason": reason
    }


def _empty_pdf_result() -> Dict[str, Any]:
    """Standard result for empty PDFs"""
    return {
        "total_pages": 0,
        "sample_pages": 0,
        "text_chars": 0,
        "text_density": 0,
        "text_page_ratio": 0,
        "image_count": 0,
        "image_page_ratio": 0,
        "pages_with_text": 0,
        "pages_with_images": 0,
        "needs_ocr": False,
        "recommended_method": "traditional",
        "confidence": "high",
        "reason": "Empty PDF"
    }


def _error_result(error: str) -> Dict[str, Any]:
    """Standard result for analysis errors"""
    return {
        "total_pages": 0,
        "sample_pages": 0,
        "text_chars": 0,
        "text_density": 0,
        "text_page_ratio": 0,
        "image_count": 0,
        "image_page_ratio": 0,
        "pages_with_text": 0,
        "pages_with_images": 0,
        "needs_ocr": True,  # Safe default
        "recommended_method": "ocr",
        "confidence": "low",
        "reason": f"Analysis failed: {error}",
        "error": error
    }


async def analyze_pdf_file(file: UploadFile) -> Dict[str, Any]:
    """
    Analyze an uploaded PDF file to determine processing method
    
    Args:
        file: Uploaded PDF file
        
    Returns:
        Analysis results and processing recommendations
    """
    # Read file content
    pdf_bytes = await file.read()
    
    # Reset file position for subsequent reads
    await file.seek(0)
    
    # Analyze the PDF content
    analysis = analyze_pdf_content(pdf_bytes)
    
    # Add file metadata
    analysis.update({
        "filename": file.filename,
        "file_size_bytes": len(pdf_bytes),
        "file_size_mb": round(len(pdf_bytes) / (1024 * 1024), 2)
    })
    
    return analysis


def get_processing_recommendation(analysis: Dict[str, Any]) -> Tuple[str, str]:
    """
    Get processing method recommendation based on analysis
    
    Args:
        analysis: PDF analysis results
        
    Returns:
        Tuple of (method, reasoning)
    """
    if analysis.get("needs_ocr", True):
        if analysis.get("confidence") == "high":
            return "mistral_ocr", f"Scanned PDF detected: {analysis.get('reason', 'Low text content')}"
        else:
            return "hybrid", f"Unclear PDF type: {analysis.get('reason', 'Mixed content detected')}"
    else:
        return "traditional", f"Text-based PDF: {analysis.get('reason', 'Good text extraction possible')}"


def log_analysis_results(analysis: Dict[str, Any], filename: str = ""):
    """Log PDF analysis results for debugging"""
    print(f"[info] PDF Analysis for {filename}:")
    print(f"  📄 Pages: {analysis.get('total_pages', 'unknown')}")
    print(f"  📝 Text density: {analysis.get('text_density', 0):.1f} chars/page")
    print(f"  📊 Text page ratio: {analysis.get('text_page_ratio', 0):.1%}")
    print(f"  🖼️  Image page ratio: {analysis.get('image_page_ratio', 0):.1%}")
    print(f"  🔧 Recommended: {analysis.get('recommended_method', 'unknown')}")
    print(f"  💡 Reason: {analysis.get('reason', 'No reason provided')}")
    print(f"  🎯 Confidence: {analysis.get('confidence', 'unknown')}")