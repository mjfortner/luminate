"""Azure Document Intelligence service for OCR-based PDF processing

This service handles scanned or image-based PDFs that require OCR using Azure's
Document Intelligence service, with parallel processing for large documents.
"""

import os
import asyncio
import time
from typing import Dict, Any, Optional, List
from fastapi import UploadFile, HTTPException
import fitz  # PyMuPDF for PDF splitting

try:
    from azure.ai.documentintelligence import DocumentIntelligenceClient
    from azure.ai.documentintelligence.models import DocumentContentFormat
    from azure.core.credentials import AzureKeyCredential
    from azure.identity import DefaultAzureCredential
    AZURE_AVAILABLE = True
except ImportError:
    AZURE_AVAILABLE = False

from config.settings import MAX_FILE_SIZE
from services.cost_tracker import track_azure_call, start_call_timer

class AzureDocumentProcessor:
    """Process PDFs using Azure Document Intelligence for OCR"""
    
    def __init__(self):
        # Check if Azure credentials are configured
        self.endpoint = os.getenv("AZURE_DOCUMENT_ENDPOINT")
        self.api_key = os.getenv("AZURE_DOCUMENT_KEY")
        
        self.configured = AZURE_AVAILABLE and bool(self.endpoint)
        
        if not AZURE_AVAILABLE:
            print("[warn] Azure Document Intelligence not available - install azure-ai-documentintelligence")
        elif not self.configured:
            print("[warn] AZURE_DOCUMENT_ENDPOINT not set, Azure Document Intelligence will be disabled")
        else:
            # Initialize the client
            try:
                if self.api_key:
                    credential = AzureKeyCredential(self.api_key)
                else:
                    # Use managed identity or default Azure credentials
                    credential = DefaultAzureCredential()
                
                self.client = DocumentIntelligenceClient(
                    endpoint=self.endpoint,
                    credential=credential
                )
                print(f"[info] Azure Document Intelligence configured with endpoint: {self.endpoint}")
            except Exception as e:
                print(f"[error] Failed to initialize Azure Document Intelligence client: {e}")
                self.configured = False
    
    def is_available(self) -> bool:
        """Check if Azure Document Intelligence is available"""
        return self.configured
    
    async def extract_text_from_pdf(
        self,
        file: UploadFile,
        user_intent: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract text from PDF using Azure Document Intelligence
        
        Args:
            file: The PDF file to process
            user_intent: Optional user intent for processing notes
            
        Returns:
            Dict with extracted text and metadata
        """
        if not self.configured:
            raise HTTPException(status_code=500, detail="Azure Document Intelligence not configured")
        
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
            print(f"[info] Processing {safe_filename} with Azure Document Intelligence ({len(pdf_bytes) / 1024:.1f}KB)")
            
            # Check document size and decide on processing strategy
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            total_pages = len(doc)
            doc.close()
            
            print(f"[info] Document has {total_pages} pages")
            
            # Use parallel processing for large documents
            if total_pages > 200:
                print(f"[info] Large document detected, using parallel chunked processing")
                print(f"[info] Estimated processing time: 3-5 minutes")
                return await self._process_pdf_parallel(pdf_bytes, safe_filename, user_intent)
            else:
                print(f"[info] Standard document size, using single API call")
                return await self._process_pdf_single(pdf_bytes, safe_filename, user_intent)
            
        except Exception as e:
            print(f"[error] Azure Document Intelligence processing failed for {safe_filename}: {e}")
            return {
                "text": f"[Error extracting text from {safe_filename}: {e}]",
                "elements": [],
                "metadata": {
                    "filename": safe_filename,
                    "method": "azure_failed",
                    "error": str(e)
                }
            }
    
    async def _process_pdf_single(self, pdf_bytes: bytes, safe_filename: str, user_intent: Optional[str]) -> Dict[str, Any]:
        """Process PDF with single API call using v4.0 API with markdown output"""
        
        print(f"[info] Starting Azure Document Intelligence processing with layout model...")
        
        # Get page count for cost tracking
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        page_count = len(doc)
        doc.close()
        
        # Start timing the API call
        start_call_timer()
        
        try:
            # v4.0 API with markdown output
            poller = self.client.begin_analyze_document(
                model_id="prebuilt-layout",
                body=pdf_bytes,
                output_content_format=DocumentContentFormat.MARKDOWN
            )
            
            result = poller.result()
            print(f"[info] Azure processing completed successfully")
            
            # Track successful API call
            track_azure_call(page_count, operation_type="prebuilt-layout", success=True)
            
            return self._format_result(result, safe_filename, user_intent)
            
        except Exception as e:
            # Track failed API call
            track_azure_call(page_count, operation_type="prebuilt-layout", success=False, error=str(e))
            raise
    
    async def _process_pdf_parallel(self, pdf_bytes: bytes, safe_filename: str, user_intent: Optional[str]) -> Dict[str, Any]:
        """Process PDF with parallel chunked processing"""
        
        try:
            # Split PDF into chunks
            chunks = self._split_pdf_into_chunks(pdf_bytes, chunk_size=100)
            print(f"[info] Split PDF into {len(chunks)} chunks of ~100 pages each")
        except Exception as e:
            print(f"[warn] Parallel processing failed during chunking: {e}")
            print(f"[info] Falling back to single API call")
            return await self._process_pdf_single(pdf_bytes, safe_filename, user_intent)
        
        # Process chunks in parallel (with concurrency limit)
        start_time = time.time()
        max_concurrent = 3  # Avoid overwhelming Azure API
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def process_chunk(chunk_data, chunk_index):
            async with semaphore:
                print(f"[info] Processing chunk {chunk_index + 1}/{len(chunks)}")
                
                # Get page count for this chunk
                chunk_doc = fitz.open(stream=chunk_data, filetype="pdf")
                chunk_pages = len(chunk_doc)
                chunk_doc.close()
                
                # Start timing the API call for this chunk
                start_call_timer()
                
                try:
                    # Create a new client call for this chunk with markdown output
                    poller = self.client.begin_analyze_document(
                        model_id="prebuilt-layout",
                        body=chunk_data,
                        output_content_format=DocumentContentFormat.MARKDOWN
                    )
                    
                    result = poller.result()
                    print(f"[info] Chunk {chunk_index + 1} completed")
                    
                    # Track successful API call for this chunk
                    track_azure_call(chunk_pages, operation_type="prebuilt-layout", success=True)
                    
                    return result, chunk_index
                    
                except Exception as e:
                    # Track failed API call for this chunk
                    track_azure_call(chunk_pages, operation_type="prebuilt-layout", success=False, error=str(e))
                    raise
        
        # Process all chunks concurrently
        tasks = [process_chunk(chunk, i) for i, chunk in enumerate(chunks)]
        chunk_results = await asyncio.gather(*tasks)
        
        elapsed = time.time() - start_time
        print(f"[info] All chunks processed in {elapsed:.1f} seconds")
        
        # Combine results from all chunks
        combined_result = self._combine_chunk_results(chunk_results)
        
        return self._format_result(combined_result, safe_filename, user_intent, 
                                 processing_method="azure_parallel")
    
    def _split_pdf_into_chunks(self, pdf_bytes: bytes, chunk_size: int = 100) -> List[bytes]:
        """Split PDF into smaller chunks for parallel processing"""
        
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)
        chunks = []
        
        for start_page in range(0, total_pages, chunk_size):
            end_page = min(start_page + chunk_size, total_pages)
            
            # Create new PDF with just this chunk of pages
            # Try different methods for PyMuPDF compatibility
            try:
                if hasattr(fitz, 'new'):
                    chunk_doc = fitz.new()  # Newer versions
                else:
                    chunk_doc = fitz.open()  # Older versions
                chunk_doc.insert_pdf(doc, from_page=start_page, to_page=end_page - 1)
            except Exception as e:
                print(f"[error] Failed to create PDF chunk: {e}")
                # If chunking fails, we'll need to raise an exception and let the caller handle fallback
                doc.close()
                raise Exception(f"PDF chunking failed: {e}, falling back to single processing")
            
            # Convert to bytes
            chunk_bytes = chunk_doc.tobytes()
            chunks.append(chunk_bytes)
            
            chunk_doc.close()
            print(f"[debug] Created chunk {len(chunks)}: pages {start_page + 1}-{end_page}")
        
        doc.close()
        return chunks
    
    def _combine_chunk_results(self, chunk_results: List[tuple]) -> Any:
        """Combine results from multiple chunks into a single result"""
        
        # Sort by chunk index to maintain page order
        chunk_results.sort(key=lambda x: x[1])
        
        combined_text = ""
        all_pages = []
        
        for result, chunk_index in chunk_results:
            # Combine text content
            if result.content:
                combined_text += result.content + "\n"
            
            # Combine page information
            if result.pages:
                all_pages.extend(result.pages)
        
        # Create a combined result object
        class CombinedResult:
            def __init__(self, content, pages):
                self.content = content
                self.pages = pages
        
        return CombinedResult(combined_text, all_pages)
    
    def _format_result(self, result, safe_filename: str, user_intent: Optional[str], 
                      processing_method: str = "azure_document_intelligence") -> Dict[str, Any]:
        """Format Azure result into standard response format with native markdown"""
        
        # Extract text content (should already be in markdown format from Azure)
        extracted_text = ""
        total_pages = len(result.pages) if hasattr(result, 'pages') and result.pages else 1
        
        if hasattr(result, 'content') and result.content:
            # Azure returns native markdown content with ContentFormat.MARKDOWN
            extracted_text = result.content
            print(f"[info] Received native markdown content from Azure ({len(extracted_text)} chars)")
        else:
            # Fallback: extract text page by page
            if hasattr(result, 'pages') and result.pages:
                for page_num, page in enumerate(result.pages, 1):
                    extracted_text += f"\n## Page {page_num}\n\n"
                    if hasattr(page, 'lines'):
                        for line in page.lines:
                            extracted_text += line.content + "\n"
                    extracted_text += "\n"
        
        # Format text with document boundaries (markdown style)
        formatted_text = f"\n\n# Document: {safe_filename}\n\n{extracted_text}\n\n---\n\n"
        
        # Calculate cost
        estimated_cost = total_pages * 0.001
        
        # Build metadata
        metadata = {
            "filename": safe_filename,
            "method": processing_method,
            "total_pages": total_pages,
            "estimated_cost": round(estimated_cost, 6),
            "char_count": len(extracted_text),
            "user_intent": user_intent,
            "confidence": "high",
            "processing_notes": f"Processed with Azure Document Intelligence ({'parallel' if 'parallel' in processing_method else 'single'} mode)"
        }
        
        print(f"[info] Azure extracted {len(extracted_text)} chars from {total_pages} pages in {safe_filename}")
        print(f"[info] Estimated cost: ${estimated_cost:.6f}")
        
        return {
            "text": formatted_text,
            "elements": [],
            "metadata": metadata
        }
    
    def estimate_cost(self, total_pages: int) -> Dict[str, Any]:
        """Calculate cost estimates for Azure Document Intelligence processing"""
        
        # Azure Document Intelligence pricing (approximate)
        azure_cost = total_pages * 0.001  # $0.001 per page
        
        # Comparison with other services
        google_doc_ai_cost = total_pages / 1000 * 1.50  # $1.50 per 1K pages
        
        return {
            "pages": total_pages,
            "azure_cost": round(azure_cost, 6),
            "google_doc_ai_cost": round(google_doc_ai_cost, 4),
            "vs_google_savings": round(google_doc_ai_cost - azure_cost, 4),
            "vs_google_percent": round((1 - azure_cost / google_doc_ai_cost) * 100, 1) if google_doc_ai_cost > 0 else 0,
            "processing_method": "azure_document_intelligence"
        }


# Global processor instance
_azure_processor = None

def get_azure_document_processor() -> AzureDocumentProcessor:
    """Get or create the global Azure Document processor instance"""
    global _azure_processor
    if _azure_processor is None:
        _azure_processor = AzureDocumentProcessor()
    return _azure_processor

async def extract_text_from_pdf_with_azure(
    file: UploadFile,
    user_intent: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convenience function for Azure Document Intelligence PDF processing
    """
    processor = get_azure_document_processor()
    return await processor.extract_text_from_pdf(file, user_intent)

def is_azure_document_available() -> bool:
    """Check if Azure Document Intelligence is available"""
    processor = get_azure_document_processor()
    return processor.is_available()

def calculate_azure_processing_cost(pages: int) -> float:
    """Calculate the cost to process a document with the given number of pages"""
    return pages * 0.001  # $0.001 per page