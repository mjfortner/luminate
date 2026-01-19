"""Docling PDF processing service

This service uses IBM's Docling library for advanced PDF document extraction
with semantic understanding and structure preservation.
"""

import os
import asyncio
from typing import Dict, Any, List, Optional
from fastapi import UploadFile, HTTPException

from config.settings import MAX_FILE_SIZE

# Check if Docling should be disabled via environment variable (useful for Cloud Run)
DOCLING_DISABLED = os.getenv("DISABLE_DOCLING", "false").lower() == "true"

try:
    if DOCLING_DISABLED:
        raise ImportError("Docling disabled via DISABLE_DOCLING environment variable")
    from docling.document_converter import DocumentConverter
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import PdfFormatOption
    from docling.datamodel.document import DocumentStream
    DOCLING_AVAILABLE = True
except ImportError as e:
    DOCLING_AVAILABLE = False
    if DOCLING_DISABLED:
        print("[info] Docling disabled via environment variable")
    else:
        print(f"[warn] Docling not available: {e}")


class DoclingProcessor:
    """Process PDFs using Docling for semantic extraction and structure preservation"""
    
    def __init__(self):
        if not DOCLING_AVAILABLE:
            print("[warn] Docling not available - install docling library")
            self.configured = False
            return
        
        # Configure Docling with performance optimizations for local processing
        try:
            pipeline_options = PdfPipelineOptions()
            
            # Performance optimizations for local processing
            pipeline_options.do_ocr = False  # Disable OCR initially for speed (enable only if needed)
            pipeline_options.do_table_structure = True  # Keep table extraction (valuable for educational content)
            
            # Optimize table processing for speed
            if hasattr(pipeline_options, 'table_structure_options'):
                pipeline_options.table_structure_options.do_cell_matching = False  # Disable for speed
            
            # Create converter with performance-optimized settings
            self.converter = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)
                }
            )
            self.configured = True
            print(f"[info] Docling processor configured successfully")
        except Exception as e:
            print(f"[error] Failed to initialize Docling processor: {e}")
            self.configured = False
    
    def is_available(self) -> bool:
        """Check if Docling is available and configured"""
        return self.configured
    
    async def extract_text_from_pdf(
        self,
        file: UploadFile,
        user_intent: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract text and structure from PDF using Docling
        
        Args:
            file: The PDF file to process
            user_intent: Optional user intent for processing notes
            
        Returns:
            Dict with extracted text, elements, and metadata
        """
        if not self.configured:
            raise HTTPException(status_code=500, detail="Docling processor not configured")
        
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
            file_size_mb = len(pdf_bytes) / (1024 * 1024)
            print(f"[info] Processing {safe_filename} with Docling ({file_size_mb:.1f}MB)")
            
            # For very large files, provide a warning about processing time
            if file_size_mb > 50:
                print(f"[warn] Large file detected ({file_size_mb:.1f}MB) - Docling processing may take several minutes")
                print(f"[info] Consider using cloud deployment for faster processing of large files")
            
            # Process PDF with Docling - run in thread pool with limited threads for async compatibility
            import concurrent.futures
            
            # Use a smaller thread pool for local processing to avoid overwhelming the system
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(
                    executor, 
                    self._process_pdf_sync, 
                    pdf_bytes, 
                    safe_filename
                )
            
            # Add user intent to metadata
            if result.get("metadata"):
                result["metadata"]["user_intent"] = user_intent
            
            return result
            
        except Exception as e:
            print(f"[error] Docling processing failed for {safe_filename}: {e}")
            return {
                "text": f"[Error extracting text from {safe_filename}: {e}]",
                "elements": [],
                "metadata": {
                    "filename": safe_filename,
                    "method": "docling_failed",
                    "error": str(e)
                }
            }
    
    def _process_pdf_sync(self, pdf_bytes: bytes, safe_filename: str) -> Dict[str, Any]:
        """Process PDF synchronously (called from async executor)"""
        import tempfile
        import os
        
        # Try DocumentStream first, fallback to temporary file
        try:
            # Attempt to use DocumentStream for in-memory processing
            import io
            pdf_stream = io.BytesIO(pdf_bytes)
            doc_stream = DocumentStream(
                name=safe_filename,
                stream=pdf_stream
            )
            print(f"[info] Starting Docling document conversion with DocumentStream...")
            conversion_result = self.converter.convert(doc_stream)
            print(f"[info] Docling conversion completed successfully")
        except Exception as stream_error:
            print(f"[debug] DocumentStream failed: {stream_error}")
            print(f"[info] Falling back to temporary file approach...")
            
            # Fallback: Docling requires a file path, not a BytesIO object
            # Create a temporary file
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp_file:
                temp_file.write(pdf_bytes)
                temp_path = temp_file.name
            
            try:
                # Process with Docling using file path
                print(f"[info] Starting Docling document conversion with file path...")
                conversion_result = self.converter.convert(temp_path)
                print(f"[info] Docling conversion completed successfully")
            finally:
                # Clean up temporary file
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass  # File might already be deleted
        
        # Extract the document
        document = conversion_result.document
        
        # Get the main text content
        extracted_text = document.export_to_markdown()
        
        # Extract semantic elements for enhanced processing
        elements = self._extract_document_elements(document)
        
        # Format text with document boundaries
        formatted_text = f"\n\n--- START OF DOCUMENT: {safe_filename} ---\n\n{extracted_text}\n\n--- END OF DOCUMENT: {safe_filename} ---\n\n"
        
        # Build comprehensive metadata
        metadata = self._build_metadata(document, safe_filename, len(extracted_text))
        
        print(f"[info] Docling extracted {len(extracted_text)} chars from {metadata.get('total_pages', 'unknown')} pages in {safe_filename}")
        print(f"[info] Document structure: {len(elements)} semantic elements")
        
        return {
            "text": formatted_text,
            "elements": elements,
            "metadata": metadata
        }
    
    def _extract_document_elements(self, document) -> List[Dict[str, Any]]:
        """Extract semantic elements from Docling document"""
        elements = []
        
        try:
            # Extract document structure information
            if hasattr(document, 'body') and document.body:
                for item in document.body.body:
                    element_data = {
                        "type": item.__class__.__name__,
                        "content": getattr(item, 'text', ''),
                        "level": getattr(item, 'level', None),
                        "prov": getattr(item, 'prov', []),
                    }
                    
                    # Add bounding box information if available
                    if hasattr(item, 'prov') and item.prov:
                        for prov in item.prov:
                            if hasattr(prov, 'bbox'):
                                element_data["bbox"] = {
                                    "l": prov.bbox.l,
                                    "t": prov.bbox.t, 
                                    "r": prov.bbox.r,
                                    "b": prov.bbox.b,
                                    "page": prov.page if hasattr(prov, 'page') else None
                                }
                                break
                    
                    elements.append(element_data)
            
            # Extract tables separately
            if hasattr(document, 'tables') and document.tables:
                for table in document.tables:
                    table_data = {
                        "type": "Table",
                        "content": self._format_table(table),
                        "rows": len(table.data) if hasattr(table, 'data') else 0,
                        "cols": len(table.data[0]) if hasattr(table, 'data') and table.data else 0
                    }
                    elements.append(table_data)
            
        except Exception as e:
            print(f"[warn] Failed to extract document elements: {e}")
        
        return elements
    
    def _format_table(self, table) -> str:
        """Format table data as markdown"""
        try:
            if not hasattr(table, 'data') or not table.data:
                return "[Empty table]"
            
            # Simple markdown table formatting
            rows = []
            for i, row in enumerate(table.data):
                formatted_row = " | ".join(str(cell) for cell in row)
                rows.append(f"| {formatted_row} |")
                
                # Add header separator after first row
                if i == 0:
                    separator = " | ".join(["---"] * len(row))
                    rows.append(f"| {separator} |")
            
            return "\n".join(rows)
        except Exception as e:
            print(f"[warn] Failed to format table: {e}")
            return "[Table formatting failed]"
    
    def _build_metadata(self, document, safe_filename: str, char_count: int) -> Dict[str, Any]:
        """Build comprehensive metadata from Docling document"""
        metadata = {
            "filename": safe_filename,
            "method": "docling",
            "char_count": char_count,
            "confidence": "high",
            "processing_notes": "Processed with Docling for semantic understanding"
        }
        
        try:
            # Extract page count
            if hasattr(document, 'pages') and document.pages:
                metadata["total_pages"] = len(document.pages)
            
            # Extract document structure information
            if hasattr(document, 'body') and document.body:
                structure_info = {
                    "has_structure": True,
                    "semantic_elements": len(document.body.body) if hasattr(document.body, 'body') else 0
                }
                metadata.update(structure_info)
            
            # Extract table information
            if hasattr(document, 'tables') and document.tables:
                metadata["tables_count"] = len(document.tables)
            
            # Extract figures information  
            if hasattr(document, 'figures') and document.figures:
                metadata["figures_count"] = len(document.figures)
                
        except Exception as e:
            print(f"[warn] Failed to extract some metadata: {e}")
        
        return metadata


# Global processor instance
_docling_processor = None

def get_docling_processor() -> DoclingProcessor:
    """Get or create the global Docling processor instance"""
    global _docling_processor
    if _docling_processor is None:
        _docling_processor = DoclingProcessor()
    return _docling_processor

async def extract_text_from_pdf_with_docling(
    file: UploadFile,
    user_intent: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convenience function for Docling PDF processing
    """
    processor = get_docling_processor()
    return await processor.extract_text_from_pdf(file, user_intent)

def is_docling_available() -> bool:
    """Check if Docling is available"""
    processor = get_docling_processor()
    return processor.is_available()