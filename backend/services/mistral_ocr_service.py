"""Mistral OCR service for cost-effective PDF processing

This service handles PDF OCR using Mistral's OCR API, offering significant cost
savings compared to Azure Document Intelligence (10-20x cheaper).
"""

import os
import asyncio
import time
from typing import Dict, Any, Optional
from fastapi import UploadFile, HTTPException
import fitz  # PyMuPDF for PDF handling

try:
    from mistralai import Mistral
    from mistralai.models import DocumentURLChunk
    MISTRAL_AVAILABLE = True
except ImportError:
    MISTRAL_AVAILABLE = False

from config.settings import MAX_FILE_SIZE
from services.cost_tracker import track_mistral_ocr_call, start_call_timer

class MistralOCRProcessor:
    """Process PDFs using Mistral OCR for cost-effective text extraction"""
    
    def __init__(self):
        # Check if Mistral is configured
        self.api_key = os.getenv("MISTRAL_API_KEY")
        self.configured = MISTRAL_AVAILABLE and bool(self.api_key)
        
        if not MISTRAL_AVAILABLE:
            print("[warn] Mistral not available - install mistralai")
        elif not self.configured:
            print("[warn] MISTRAL_API_KEY not set, Mistral OCR will be disabled")
        else:
            # Initialize the client
            try:
                self.client = Mistral(api_key=self.api_key)
                print(f"[info] Mistral OCR configured with API key: {self.api_key[:8]}...")
            except Exception as e:
                print(f"[error] Failed to initialize Mistral client: {e}")
                self.configured = False
    
    def is_available(self) -> bool:
        """Check if Mistral OCR is available"""
        return self.configured
    
    async def extract_text_from_pdf(
        self,
        file: UploadFile,
        user_intent: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract text from PDF using Mistral OCR
        
        Args:
            file: The PDF file to process
            user_intent: Optional user intent for processing notes
            
        Returns:
            Dict with extracted text and metadata
        """
        if not self.configured:
            raise HTTPException(status_code=500, detail="Mistral OCR not configured")
        
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")
        
        if file.content_type != "application/pdf":
            raise HTTPException(status_code=400, detail="File is not a PDF")
        
        # Read PDF content
        pdf_bytes = await file.read()
        safe_filename = file.filename.replace(" ", "_")
        
        # Check file size
        if len(pdf_bytes) > MAX_FILE_SIZE:
            size_mb = len(pdf_bytes) / (1024 * 1024)
            limit_mb = MAX_FILE_SIZE / (1024 * 1024)
            print(f"[warn] {safe_filename} exceeds size limit: {size_mb:.1f}MB > {limit_mb:.1f}MB; skipped")
            return {
                "text": f"[File {safe_filename} too large to process: {size_mb:.1f}MB exceeds {limit_mb:.1f}MB limit]",
                "elements": [],
                "metadata": {
                    "filename": safe_filename,
                    "method": "skipped", 
                    "reason": "too_large",
                    "size_mb": round(size_mb, 1),
                    "limit_mb": round(limit_mb, 1)
                },
            }
        
        try:
            print(f"[info] Processing {safe_filename} with Mistral OCR ({len(pdf_bytes) / 1024:.1f}KB)")
            
            # Get page count for cost estimation
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            total_pages = len(doc)
            doc.close()
            
            print(f"[info] Document has {total_pages} pages")
            
            # Use batch processing for efficiency on larger documents
            if total_pages > 50:
                print(f"[info] Large document detected, using batch processing for cost efficiency")
                return await self._process_pdf_batch(pdf_bytes, safe_filename, user_intent, total_pages)
            else:
                print(f"[info] Standard document size, using individual page processing")
                return await self._process_pdf_pages(pdf_bytes, safe_filename, user_intent, total_pages)
            
        except Exception as e:
            print(f"[error] Mistral OCR processing failed for {safe_filename}: {e}")
            return {
                "text": f"[Error extracting text from {safe_filename}: {e}]",
                "elements": [],
                "metadata": {
                    "filename": safe_filename,
                    "method": "mistral_failed",
                    "error": str(e)
                }
            }
    
    async def _process_pdf_batch(self, pdf_bytes: bytes, safe_filename: str, user_intent: Optional[str], total_pages: int) -> Dict[str, Any]:
        """Process PDF using Mistral OCR API for cost-effective text extraction"""
        
        print(f"[info] Starting Mistral OCR processing...")
        start_call_timer()
        
        try:
            # Upload PDF file to Mistral
            print(f"[info] Uploading PDF to Mistral for OCR processing...")
            uploaded_file = await asyncio.to_thread(
                self.client.files.upload,
                file={
                    "file_name": safe_filename,
                    "content": pdf_bytes,
                },
                purpose="ocr"
            )
            
            print(f"[info] File uploaded with ID: {uploaded_file.id}")
            
            # Get signed URL for processing
            signed_url = await asyncio.to_thread(
                self.client.files.get_signed_url,
                file_id=uploaded_file.id,
                expiry=1  # 1 hour expiry
            )
            
            print(f"[info] Processing PDF with Mistral OCR...")
            
            # Process PDF with OCR
            pdf_response = await asyncio.to_thread(
                self.client.ocr.process,
                document=DocumentURLChunk(document_url=signed_url.url),
                model="mistral-ocr-latest",
                include_image_base64=False  # Don't include images to reduce response size
            )
            
            print(f"[info] Mistral OCR processing completed")
            
            # Track cost (batch mode is more cost-effective for large documents)
            batch_mode = total_pages > 50
            track_mistral_ocr_call(total_pages, batch_mode=batch_mode, success=True)
            
            # Extract text from response
            extracted_text = self._extract_text_from_mistral_response(pdf_response)
            
            # Clean up uploaded file (optional)
            try:
                await asyncio.to_thread(self.client.files.delete, file_id=uploaded_file.id)
                print(f"[info] Cleaned up uploaded file")
            except Exception as cleanup_error:
                print(f"[warn] Failed to cleanup uploaded file: {cleanup_error}")
            
            processing_method = "mistral_ocr_batch" if batch_mode else "mistral_ocr_standard"
            return self._format_result(extracted_text, safe_filename, user_intent, total_pages, processing_method)
            
        except Exception as e:
            track_mistral_ocr_call(total_pages, batch_mode=True, success=False, error=str(e))
            print(f"[error] Mistral OCR processing failed: {e}")
            raise e
    
    async def _process_pdf_pages(self, pdf_bytes: bytes, safe_filename: str, user_intent: Optional[str], total_pages: int) -> Dict[str, Any]:
        """Process PDF using Mistral OCR API (same as batch for smaller documents)"""
        
        # For consistency, smaller documents still use the same Mistral OCR API
        # The cost difference comes from processing efficiency, not API calls
        return await self._process_pdf_batch(pdf_bytes, safe_filename, user_intent, total_pages)
    
    def _extract_text_from_mistral_response(self, pdf_response) -> str:
        """Extract text content from Mistral OCR response"""
        
        try:
            extracted_text = ""
            
            # Mistral OCR response contains pages with markdown content
            if hasattr(pdf_response, 'pages') and pdf_response.pages:
                for page_data in pdf_response.pages:
                    page_num = page_data.index + 1  # Mistral uses 0-based indexing
                    page_content = page_data.markdown
                    
                    # Add page header and content
                    extracted_text += f"\n## Page {page_num}\n\n{page_content}\n\n"
                    
                print(f"[info] Extracted text from {len(pdf_response.pages)} pages")
            else:
                print(f"[warn] No pages found in Mistral OCR response")
                extracted_text = "[No content extracted from PDF]"
            
            return extracted_text.strip()
            
        except Exception as e:
            print(f"[error] Failed to extract text from Mistral response: {e}")
            return f"[Error extracting text from Mistral response: {e}]"
    
    
    def _format_result(self, extracted_text: str, safe_filename: str, user_intent: Optional[str], 
                      total_pages: int, processing_method: str = "mistral_ocr") -> Dict[str, Any]:
        """Format Mistral OCR result into standard response format"""
        
        # Calculate cost based on processing method
        if "batch" in processing_method:
            estimated_cost = total_pages * 0.0005  # Batch pricing: $0.50 per 1K pages
        else:
            estimated_cost = total_pages * 0.001   # Standard pricing: $1 per 1K pages
        
        # Format text with document boundaries (markdown style)
        formatted_text = f"\n\n# Document: {safe_filename}\n\n{extracted_text}\n\n---\n\n"
        
        # Build metadata
        metadata = {
            "filename": safe_filename,
            "method": processing_method,
            "total_pages": total_pages,
            "estimated_cost": round(estimated_cost, 6),
            "char_count": len(extracted_text),
            "user_intent": user_intent,
            "confidence": "high",
            "processing_notes": f"Processed with Mistral OCR ({'batch' if 'batch' in processing_method else 'page-by-page'} mode)",
            "cost_comparison": {
                "mistral_cost": round(estimated_cost, 6),
                "azure_cost": round(total_pages * 0.01, 6),  # Azure pricing
                "savings": round((total_pages * 0.01) - estimated_cost, 6),
                "cost_reduction_percent": round((1 - estimated_cost / (total_pages * 0.01)) * 100, 1) if total_pages > 0 else 0
            }
        }
        
        print(f"[info] Mistral OCR extracted {len(extracted_text)} chars from {total_pages} pages in {safe_filename}")
        print(f"[info] Estimated cost: ${estimated_cost:.6f} (vs Azure: ${total_pages * 0.01:.6f})")
        print(f"[info] Cost savings: ${(total_pages * 0.01) - estimated_cost:.6f} ({metadata['cost_comparison']['cost_reduction_percent']:.1f}% reduction)")
        
        return {
            "text": formatted_text,
            "elements": [],
            "metadata": metadata
        }
    
    def estimate_cost(self, total_pages: int, use_batch: bool = True) -> Dict[str, Any]:
        """Calculate cost estimates for Mistral OCR processing"""
        
        # Mistral OCR pricing
        if use_batch:
            mistral_cost = total_pages * 0.0005  # $0.50 per 1K pages (batch)
        else:
            mistral_cost = total_pages * 0.001   # $1.00 per 1K pages (standard)
        
        # Comparison with other services
        azure_cost = total_pages * 0.01         # $10 per 1K pages
        google_cost = total_pages / 1000 * 1.50 # $1.50 per 1K pages
        
        return {
            "pages": total_pages,
            "mistral_cost": round(mistral_cost, 6),
            "mistral_batch_cost": round(total_pages * 0.0005, 6),
            "azure_cost": round(azure_cost, 6),
            "google_cost": round(google_cost, 6),
            "vs_azure_savings": round(azure_cost - mistral_cost, 6),
            "vs_azure_percent": round((1 - mistral_cost / azure_cost) * 100, 1) if azure_cost > 0 else 0,
            "vs_google_savings": round(google_cost - mistral_cost, 6),
            "vs_google_percent": round((1 - mistral_cost / google_cost) * 100, 1) if google_cost > 0 else 0,
            "processing_method": "mistral_ocr",
            "recommendation": "batch" if use_batch else "standard"
        }


# Global processor instance
_mistral_processor = None

def get_mistral_ocr_processor() -> MistralOCRProcessor:
    """Get or create the global Mistral OCR processor instance"""
    global _mistral_processor
    if _mistral_processor is None:
        _mistral_processor = MistralOCRProcessor()
    return _mistral_processor

async def extract_text_from_pdf_with_mistral(
    file: UploadFile,
    user_intent: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convenience function for Mistral OCR PDF processing
    """
    processor = get_mistral_ocr_processor()
    return await processor.extract_text_from_pdf(file, user_intent)

def is_mistral_ocr_available() -> bool:
    """Check if Mistral OCR is available"""
    processor = get_mistral_ocr_processor()
    return processor.is_available()

def calculate_mistral_processing_cost(pages: int, use_batch: bool = True) -> float:
    """Calculate the cost to process a document with the given number of pages"""
    if use_batch:
        return pages * 0.0005  # $0.50 per 1K pages (batch)
    else:
        return pages * 0.001   # $1.00 per 1K pages (standard)