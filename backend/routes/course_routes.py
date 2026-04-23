import time
import uuid
import logging
import asyncio
import math
import json
import re
from typing import List, Optional
from fastapi import APIRouter, File, UploadFile, Form, HTTPException, Request, Depends
from fastapi.security import HTTPAuthorizationCredentials

from services.pdf_service import extract_text_from_pdfs, extract_structured_content_from_pdf
from services.vector_service import CourseVectorDB
from services.course_service import generate_structure_from_chunks, create_course_from_data
from services.structural_mapper import structural_mapper
from services.progress_tracking import set_progress, is_cancelled, register_task, cleanup_task
from middleware.auth_middleware import require_auth, optional_auth, get_user_id_from_request
from services.llm_service import call_llm_async_with_retry
from services.validation_service import validate_and_clean_content, validate_and_clean_quiz, validate_and_clean_flashcards
from utils.chunking import simple_chunk_text_for_storage, parallel_chunk_documents
from utils.semantic_clustering import cluster_chunks_from_multiple_documents
from services.vector_service import embedding_model
from utils.logging_utils import setup_logging, capture_stdout_to_logs
from services.cost_tracker import (
    reset_cost_tracker, 
    print_cost_summary,
    track_openai_call,
    track_google_call,
    track_azure_call,
    start_call_timer
)
from config.settings import MODEL_CONFIG

router = APIRouter()

# Initialize logging for this module
llm_logger = setup_logging()

async def _create_focused_query(section_title: str, subsection_title: str, key_terms: List[str], content_type: str) -> str:
    """
    Use an LLM to create optimal, focused queries for vector search.
    
    The LLM understands semantic relationships and can build queries that target
    specific topics while avoiding related but distinct concepts.
    """
    primary_topic = subsection_title.strip() if subsection_title else section_title.strip()
    
    if not key_terms:
        return primary_topic
    
    # Use LLM to optimize the query
    query_optimization_prompt = f"""You are a search expert. Create a natural search query to find content about "{subsection_title}" in academic documents.

CONTEXT:
- Section: "{section_title}"
- Subsection: "{subsection_title}"
- Content Type: {content_type}
- Key Terms Available: {', '.join(key_terms)}

GOAL: Create a search query that uses natural language similar to how the topic would be discussed in the original document.

GUIDELINES:
1. Use natural phrasing, not just keywords
2. Include 1-2 key terms from the list if relevant
3. Keep it conversational and readable (5-12 words)
4. Match the tone of academic writing
5. Focus on the main concept, not every detail

EXAMPLES:
- For "The Melian Dialogue": Use "Melian dialogue Thucydides power politics" NOT "Melian Dialogue Might Makes Right Thucydides"
- For "DNA Replication Process": Use "DNA replication process enzymes" NOT "DNA replication enzymes transcription"
- For "Solar Corona Structure": Use "solar corona structure temperature" NOT "solar atmosphere corona layers fusion"

Return only the search query, nothing else."""

    try:
        optimized_query = await call_llm_async_with_retry(
            prompt=query_optimization_prompt,
            model=MODEL_CONFIG.get("classification_tasks", "gpt-4.1-nano"),  # Use fast model for simple task
            response_format="text",  # Expect plain text response, not JSON
            llm_logger=llm_logger
        )
        
        # Clean and validate the response
        cleaned_query = optimized_query.strip().strip('"').strip("'") if optimized_query else ""
        
        # Enhanced validation with better debugging
        if not cleaned_query:
            print(f"⚠️ LLM returned empty query (original: '{optimized_query}'), using fallback")
        elif len(cleaned_query) > 200:
            print(f"⚠️ LLM query too long ({len(cleaned_query)} chars): '{cleaned_query[:50]}...', using fallback")
        elif len(cleaned_query.split()) < 2:
            print(f"⚠️ LLM query too short ('{cleaned_query}'), using fallback")
        else:
            print(f"🎯 LLM-optimized query: '{cleaned_query}' (from {len(key_terms)} key terms)")
            return cleaned_query
        
        # Fallback if LLM fails validation
        best_terms = [term for term in key_terms if len(term.split()) <= 2][:2]
        fallback_query = f"{primary_topic} {' '.join(best_terms)}".strip()
        print(f"🔄 Using fallback query: '{fallback_query}'")
        return fallback_query
        
    except Exception as e:
        print(f"⚠️ Query optimization failed: {e}, using fallback")
        # Fallback to simple combination
        best_terms = [term for term in key_terms if len(term.split()) <= 2][:2]
        fallback_query = f"{primary_topic} {' '.join(best_terms)}".strip()
        return fallback_query


async def _generate_course_task(
    files: list[UploadFile],
    progress_id: str,
    file_priorities: Optional[str] = None,
    user_instructions: Optional[str] = None,
    user_id: Optional[str] = None,
    user_jwt: Optional[str] = None
):
    """Internal course generation task that can be cancelled"""
    start_time = time.time()
    course_id = f"course_{int(time.time())}_{uuid.uuid4().hex[:8]}"
    vector_db = None
    
    # Reset cost tracker for this session
    reset_cost_tracker()
    
    # Log the start of course generation
    logging.info("=" * 100)
    logging.info("🚀 STARTING COURSE GENERATION")
    logging.info(f"Course ID: {course_id}")
    logging.info(f"Files: {[f.filename for f in files]}")
    logging.info(f"Progress ID: {progress_id}")
    logging.info(f"User Instructions: {user_instructions}")
    logging.info("=" * 100)
    
    # Defensive: progress_id may be None or invalid
    if not progress_id or not isinstance(progress_id, str) or progress_id == "":
        progress_id = f"progress_{uuid.uuid4().hex[:8]}"
    progress_id = str(progress_id)
    set_progress(progress_id, 0, "Starting course generation")
    
    print(f"\n=== STARTING COURSE GENERATION (Vector DB) ===")
    print(f"Course ID: {course_id}")
    
    # Capture all stdout (print statements) to the course generation log
    with capture_stdout_to_logs():
        try:
            if not files:
                set_progress(progress_id, 100, "Error: No files uploaded.", error="No files uploaded.")
                raise HTTPException(status_code=400, detail="No files uploaded.")

            # === PHASE 0: SAFETY & PREFERENCE ANALYSIS ===
            set_progress(progress_id, 1, "Analyzing user preferences and safety checking")
            print(f"\n🛡️  PHASE 0: Safety & Preference Analysis")
            
            # Import needed functions at the top of the handler
            from services.course_service import _sanitize_user_instructions_with_llm
            from services.preference_integration import parse_user_preferences
            
            # Step 1: Safety checking first
            sanitized_instructions = None
            user_preferences = None
            
            if user_instructions and user_instructions.strip():
                print(f"🛡️  Step 1: Safety checking user instructions...")
                sanitized_instructions = await _sanitize_user_instructions_with_llm(user_instructions, llm_logger)
                
                if sanitized_instructions:
                    print(f"✅ User instructions passed safety check: {sanitized_instructions}")
                    logging.info(f"✅ Safety check passed - sanitized instructions: {sanitized_instructions}")
                    
                    # Step 2: Analyze preferences once (right after safety check)
                    print(f"🎯 Step 2: Analyzing user source preferences...")
                    set_progress(progress_id, 2, "Analyzing learning preferences")
                    
                    # We'll analyze preferences after we get file metadata, but prepare the structure here
                    user_preference_context = {
                        "original_instructions": user_instructions,
                        "sanitized_instructions": sanitized_instructions,
                        "analysis_pending": True
                    }
                else:
                    print(f"❌ User instructions failed safety check, proceeding without preferences")
                    logging.warning(f"❌ User instructions rejected by safety filter: {user_instructions}")
                    user_preference_context = {
                        "original_instructions": user_instructions,
                        "sanitized_instructions": None,
                        "rejected": True,
                        "analysis_pending": False
                    }
            else:
                print(f"ℹ️  No user instructions provided, using standard approach")
                user_preference_context = {
                    "original_instructions": None,
                    "sanitized_instructions": None,
                    "analysis_pending": False
                }
    
            # === PHASE 1: DOCUMENT PROCESSING ===
            set_progress(progress_id, 5, "Extracting text from PDFs")
            print(f"\n📄 PHASE 1: Document Processing")
            
            # Extract text from PDFs (process each document separately for clustering)
            set_progress(progress_id, 5, "Processing individual documents")
            print(f"📄 Processing {len(files)} documents individually for semantic clustering...")
            
            # Process file priorities if provided
            processed_files = files
            if file_priorities:
                try:
                    priorities_data = json.loads(file_priorities)
                    priority_map = {item['filename']: item['priority'] for item in priorities_data}
                    
                    # Sort files by priority (lower number = higher priority)
                    processed_files = sorted(files, key=lambda f: priority_map.get(f.filename, 999))
                    
                    print(f"📊 File processing order by priority:")
                    for i, file in enumerate(processed_files):
                        priority = priority_map.get(file.filename, 999)
                        print(f"  {i+1}. {file.filename} (priority: {priority})")
                        
                except (json.JSONDecodeError, KeyError) as e:
                    print(f"⚠️ Invalid priority data, processing files in upload order: {e}")
                    processed_files = files
            
            # PASS 1: Extract metadata from documents for preference analysis (PARALLELIZED)
            print(f"📊 Pass 1: Extracting document metadata for preference analysis...")
            extracted_documents = []  # Store extracted data for second pass
            source_metadata_for_preferences = []  # Collect metadata for preference analysis
            failed_extractions = []
            
            # STRESS TEST: Remove document processing limits too!
            structure_mapping_semaphore = asyncio.Semaphore(50)  # Process ALL documents concurrently
            
            async def process_single_document(i: int, file: UploadFile):
                """Process a single document with structure mapping"""
                async with structure_mapping_semaphore:
                    try:
                        # Pass sanitized user instructions as intent for smart PDF processing
                        file_result = await extract_structured_content_from_pdf(
                            file, 
                            user_intent=sanitized_instructions
                        )
                        if isinstance(file_result, Exception):
                            print(f"⚠️ Skipping {file.filename} due to error: {file_result}")
                            return {"failed": file.filename}
                            
                        file_text = file_result.get("text", "")
                        file_elements = file_result.get("elements", [])
                        
                        if not file_text.strip():
                            return {"failed": file.filename}
                            
                        source_filename = file.filename or f"document_{i}"
                        source_metadata = file_result.get("metadata", {})
                        
                        # Add upload order to metadata (essential for user instructions)
                        source_metadata["upload_order"] = i + 1
                        
                        # === STRUCTURAL MAPPING: Analyze document structure and classify type ===
                        print(f"🗺️  Analyzing document structure for {source_filename}...")
                        try:
                            structural_map = await structural_mapper.map_document_structure(
                                text=file_text,
                                document_id=source_filename,
                                llm_logger=llm_logger
                            )
                            
                            # Extract document type and metadata from structural analysis
                            document_type = structural_map.get("document_type", "unknown")
                            document_metadata = structural_map.get("document_metadata", {})
                            
                            # Update source metadata with structural information
                            source_metadata.update({
                                "document_type": document_type,
                                "primary_purpose": document_metadata.get("primary_purpose", "unknown"),
                                "content_style": document_metadata.get("content_style", "unknown"),
                                "typical_use": document_metadata.get("typical_use", "unknown"),
                                "structural_elements": len(structural_map.get("elements", [])),
                                "has_hierarchy": len(structural_map.get("hierarchy", {}).get("root", [])) > 0
                            })
                            
                            print(f"   ✅ Document classified as: {document_type}")
                            print(f"   📊 Found {len(structural_map.get('elements', []))} structural elements")
                            
                        except Exception as e:
                            print(f"   ⚠️  Structural mapping failed for {source_filename}: {e}")
                            print(f"   📋 Preserving document classification: {document_type}")
                            # Don't override document_type - keep the successful classification
                            structural_map = None
                        
                        # Collect metadata for preference analysis
                        preview_text = file_text[:500] if file_text else "No preview available"
                        source_metadata_for_pref = {
                            "filename": source_filename,
                            "preview": preview_text,
                            "char_count": len(file_text),
                            "page_count": source_metadata.get("total_pages", 0),
                            "document_type": document_type  # Now properly classified!
                        }
                        
                        print(f"✅ Processed {source_filename}: {len(file_text):,} chars, type: {document_type}")
                        
                        return {
                            "success": True,
                            "document_data": {
                                "filename": source_filename,
                                "text": file_text,
                                "elements": file_elements,
                                "metadata": source_metadata,
                                "structural_map": structural_map  # Add structural map for later use
                            },
                            "preference_metadata": source_metadata_for_pref
                        }
                        
                    except Exception as e:
                        print(f"❌ Error processing {file.filename}: {e}")
                        return {"failed": file.filename}
            
            # Process all documents concurrently
            print(f"🚀 Processing {len(processed_files)} documents in parallel with {structure_mapping_semaphore._value} concurrent workers...")
            document_tasks = [
                process_single_document(i, file) 
                for i, file in enumerate(processed_files)
            ]
            
            document_results = await asyncio.gather(*document_tasks, return_exceptions=True)
            
            # Process results
            for result in document_results:
                if isinstance(result, Exception):
                    print(f"❌ Document processing exception: {result}")
                    continue
                    
                if result.get("failed"):
                    failed_extractions.append(result["failed"])
                elif result.get("success"):
                    extracted_documents.append(result["document_data"])
                    source_metadata_for_preferences.append(result["preference_metadata"])
            
            if not extracted_documents:
                set_progress(progress_id, 100, "Error: No text extracted.", error="Could not extract text from any uploaded PDF.")
                raise HTTPException(status_code=400, detail="Could not extract text from any uploaded PDF.")
            
            set_progress(progress_id, 10, f"Extracted metadata from {len(extracted_documents)} documents")
            
            # Initialize structural maps collection for later use
            all_structural_maps = []  # Collect structural maps from all documents
            for doc in extracted_documents:
                if doc.get("structural_map"):
                    all_structural_maps.append(doc["structural_map"])
            
            # === PHASE 0.5: COMPLETE PREFERENCE ANALYSIS (after we have file metadata) ===
            if user_preference_context.get("analysis_pending", False):
                print(f"🎯 Completing user preference analysis with file metadata...")
                set_progress(progress_id, 11, "Completing preference analysis")
                
                try:
                    # Extract available sources and document types from metadata
                    available_sources = [meta["filename"] for meta in source_metadata_for_preferences]
                    available_doc_types = list(set(meta["document_type"] for meta in source_metadata_for_preferences))
                    
                    print(f"📄 Available sources: {available_sources}")
                    print(f"📋 Available document types: {available_doc_types}")
                    
                    # Collect all structural elements from extracted documents
                    all_structural_elements = []
                    document_context_parts = []
                    
                    for doc in extracted_documents:
                        # Add structural elements from structural mapper (high-quality LLM analysis)
                        if doc.get("structural_map") and doc["structural_map"].get("elements"):
                            # Convert StructuralElement objects to dict format for preference processing
                            for elem in doc["structural_map"]["elements"]:
                                if hasattr(elem, '__dict__'):
                                    # Convert StructuralElement object to dict
                                    elem_dict = {
                                        'title': elem.title,
                                        'type': elem.type,
                                        'level': getattr(elem, 'level', 1),
                                        'confidence': getattr(elem, 'confidence', 0.9),
                                        'start_pos': getattr(elem, 'start_pos', 0),
                                        'end_pos': getattr(elem, 'end_pos', 0),
                                        'element_id': getattr(elem, 'element_id', None),
                                        'source': 'structural_mapper'
                                    }
                                    all_structural_elements.append(elem_dict)
                                else:
                                    # Already a dict
                                    all_structural_elements.append(elem)
                        # Fallback to basic elements if structural map is missing
                        elif doc.get("elements"):
                            all_structural_elements.extend(doc["elements"])
                        
                        # Collect structural maps for document type analysis
                        if doc.get("structural_map"):
                            all_structural_maps.append(doc["structural_map"])
                        
                        # Create concise document context using structural info or text preview
                        filename = doc["metadata"].get("filename", "unknown")
                        doc_type = doc["metadata"].get("document_type", "unknown")
                        
                        if doc.get("elements"):
                            # Use structural elements for context
                            section_titles = [elem.title for elem in doc["elements"][:5] if hasattr(elem, 'title') and elem.title]
                            if section_titles:
                                context = f"File: {filename} (Type: {doc_type}) - Sections: {', '.join(section_titles)}"
                            else:
                                context = f"File: {filename} (Type: {doc_type}) - {len(doc['elements'])} structural elements found"
                        else:
                            # Fallback to text preview
                            context = f"File: {filename} (Type: {doc_type}) - Preview: {doc['text'][:200]}..."
                        
                        document_context_parts.append(context)
                    
                    combined_context = "\n".join(document_context_parts)
                    
                    # Analyze user preferences with structural elements and concise context
                    # Use first structural map if available (contains document type classification)
                    primary_structural_map = all_structural_maps[0] if all_structural_maps else None
                    
                    user_preferences = await parse_user_preferences(
                        text=combined_context,  # Concise document context
                        natural_language=sanitized_instructions,
                        llm_logger=llm_logger,
                        structural_elements=all_structural_elements,  # Pass actual structural elements
                        structural_map=primary_structural_map  # NEW: Pass structural map with document type
                    )
                    
                    print(f"✅ User preferences analyzed (generalized):")
                    print(f"   Number of preferences: {len(user_preferences)}")
                    for pref in user_preferences:
                        print(f"   - {pref.preference_type} ({pref.action.value}): {pref.target_values} (weight: {pref.weight})")
                    
                    # No section requirements needed for generalized system - handled in preferences
                    user_section_requirements = {}
                    
                    # Update preference context with analyzed preferences
                    user_preference_context.update({
                        "preferences": user_preferences,
                        "analysis_pending": False,
                        "analyzed_at_start": True
                    })
                    
                    logging.info(f"✅ Preference analysis completed - {len(user_preferences)} preferences parsed")
                    
                except Exception as e:
                    print(f"❌ Preference analysis failed, using defaults: {e}")
                    logging.error(f"❌ Preference analysis failed: {e}")
                    user_preference_context.update({
                        "preferences": None,
                        "analysis_pending": False,
                        "analysis_failed": True
                    })
    
            # === PASS 2: SECTION-AWARE CHUNKING ===
            print(f"\n📄 Pass 2: Chunking documents with section awareness...")
            set_progress(progress_id, 12, "Chunking documents with section requirements")
            
            document_chunks = []
            total_chars = 0
            successful_documents = []
            failed_documents = []
            
            # Use parallel chunking for better performance with multiple documents
            print(f"\n📊 Processing {len(extracted_documents)} documents in parallel...")
            
            if len(extracted_documents) > 1:
                # Parallel processing for multiple documents
                parallel_results, failed_filenames = await parallel_chunk_documents(
                    extracted_documents,
                    user_preferences=user_preferences if user_preference_context.get("preferences") else None,
                    max_concurrent=min(5, len(extracted_documents)),  # Limit concurrency based on document count
                    llm_logger=llm_logger
                )
                
                # Process successful results
                for chunks, updated_metadata in parallel_results:
                    # Find the corresponding document data to update metadata
                    for doc_data in extracted_documents:
                        if chunks and len(chunks) > 0:
                            # Match by filename from chunks metadata
                            chunk_filename = chunks[0].get("metadata", {}).get("source_filename")
                            if chunk_filename == doc_data["filename"]:
                                # Update document metadata
                                doc_data["metadata"].update(updated_metadata)
                                
                                # Log results
                                final_doc_type = updated_metadata.get("document_type", "unknown")
                                print(f"✅ Parallel processed {doc_data['filename']}: {len(doc_data['text']):,} chars, type: {final_doc_type}")
                                
                                # Add to results
                                document_chunks.append((doc_data["filename"], chunks))
                                total_chars += len(doc_data["text"])
                                successful_documents.append(doc_data["filename"])
                                break
                
                # Process failures
                for failed_filename in failed_filenames:
                    # Find corresponding document for size info
                    doc_size = 0
                    for doc_data in extracted_documents:
                        if doc_data["filename"] == failed_filename:
                            doc_size = len(doc_data["text"])
                            break
                    
                    failed_documents.append({
                        "filename": failed_filename,
                        "reason": "parallel_chunking_failed",
                        "size": doc_size
                    })
                    print(f"⚠️ Parallel processing failed for {failed_filename}")
                    
            else:
                # Single document - use direct processing to avoid overhead
                doc_data = extracted_documents[0]
                try:
                    doc_chunks, updated_metadata = await simple_chunk_text_for_storage(
                        doc_data["text"], 
                        doc_data["elements"], 
                        source_filename=doc_data["filename"],
                        source_metadata=doc_data["metadata"],
                        user_preferences=user_preferences if user_preference_context.get("preferences") else None,
                        structural_map=doc_data.get("structural_map"),
                        llm_logger=llm_logger
                    )
                    
                    # Update document metadata
                    doc_data["metadata"].update(updated_metadata)
                    
                    # Log results
                    final_doc_type = updated_metadata.get("document_type", "unknown")
                    print(f"✅ Processed {doc_data['filename']}: {len(doc_data['text']):,} chars, type: {final_doc_type}")
                    
                    if doc_chunks:
                        document_chunks.append((doc_data["filename"], doc_chunks))
                        total_chars += len(doc_data["text"])
                        successful_documents.append(doc_data["filename"])
                    else:
                        failed_documents.append({
                            "filename": doc_data["filename"],
                            "reason": "semantic_chunking_failed",
                            "size": len(doc_data["text"])
                        })
                        print(f"⚠️ Chunking failed for {doc_data['filename']}")
                        
                except Exception as e:
                    print(f"❌ Error processing {doc_data['filename']}: {e}")
                    failed_documents.append({
                        "filename": doc_data["filename"],
                        "reason": str(e),
                        "size": len(doc_data["text"])
                    })
            
            # Create progress message with chunking results
            total_files = len(extracted_documents)
            success_count = len(successful_documents)
            failed_count = len(failed_documents)
            
            if failed_count > 0:
                progress_msg = f"Successfully chunked {success_count}/{total_files} documents ({total_chars:,} chars)"
                if failed_count == 1:
                    progress_msg += f" • 1 document skipped due to chunking issues"
                else:
                    progress_msg += f" • {failed_count} documents skipped due to chunking issues"
            else:
                progress_msg = f"Chunked {success_count} documents ({total_chars:,} chars)"
                
            set_progress(progress_id, 15, progress_msg)
            
            if not document_chunks:
                set_progress(progress_id, 100, "Error: No valid chunks created.", error="Could not create chunks from any document.")
                raise HTTPException(status_code=400, detail="Could not create chunks from any document.")
    
            # === SEMANTIC CLUSTERING ACROSS DOCUMENTS ===
            set_progress(progress_id, 12, "Clustering similar content across documents")
            print(f"🔄 Clustering similar chunks across {len(document_chunks)} documents...")
            
            if embedding_model and len(document_chunks) > 1:
                # Cluster similar chunks across all documents
                chunks = cluster_chunks_from_multiple_documents(
                    document_chunks, 
                    embedding_model,
                    similarity_threshold=0.75  # 75% similarity threshold
                )
                set_progress(progress_id, 15, f"Clustered into {len(chunks)} knowledge units")
                print(f"📦 Semantic clustering: {sum(len(doc_chunks) for _, doc_chunks in document_chunks)} → {len(chunks)} consolidated chunks")
            else:
                # Fallback: flatten all chunks without clustering
                chunks = []
                for doc_name, doc_chunks in document_chunks:
                    for chunk in doc_chunks:
                        if 'metadata' not in chunk:
                            chunk['metadata'] = {}
                        chunk['metadata']['filename'] = doc_name
                        chunks.append(chunk)
                set_progress(progress_id, 15, f"No clustering: {len(chunks)} individual chunks")
                print(f"📄 No clustering applied: {len(chunks)} individual chunks")
            
            if not chunks:
                set_progress(progress_id, 100, "Error: No valid content chunks.", error="No valid content chunks created.")
                raise HTTPException(status_code=400, detail="No valid content chunks created.")
                
            # Prepare combined text for structure generation (from clustered chunks)
            combined_text = "\n\n".join([chunk["content"] for chunk in chunks])
            print(f"📊 Final clustered content: {len(combined_text):,} characters in {len(chunks)} knowledge units")
            
            # === PHASE 2: VECTOR DATABASE SETUP ===
            set_progress(progress_id, 20, "Setting up vector database")
            print(f"\n🗄️ PHASE 2: Vector Database Setup")
            
            vector_db = CourseVectorDB(course_id)
            
            # Extract content and prepare rich metadata for vector storage with defensive fallbacks
            chunk_texts = [chunk["content"] for chunk in chunks]
            chunk_metadata = []
            
            for i, chunk in enumerate(chunks):
                try:
                    metadata = chunk.get("metadata", {})
                    cluster_info = metadata.get("cluster_info", {})
                    
                    # Defensive extraction with fallbacks
                    source_documents = cluster_info.get("source_documents", [])
                    if not isinstance(source_documents, list):
                        source_documents = [str(source_documents)] if source_documents else ["unknown"]
                    
                    document_types = cluster_info.get("document_types", [])
                    if not isinstance(document_types, list):
                        document_types = [str(document_types)] if document_types else ["unknown"]
                    
                    content_segments = metadata.get("content_segments", [])
                    if not isinstance(content_segments, list):
                        content_segments = []
                    
                    # Extract page numbers with validation
                    page_numbers = []
                    try:
                        for seg in content_segments:
                            if isinstance(seg, dict) and seg.get("page_number"):
                                page_num = seg["page_number"]
                                if isinstance(page_num, (int, float)) and page_num > 0:
                                    page_numbers.append(int(page_num))
                    except Exception as e:
                        print(f"[warn] Failed to extract page numbers for chunk {i}: {e}")
                        page_numbers = []
                    
                    # Build metadata with robust fallbacks
                    chunk_meta = {
                        "chunk_id": i,
                        "char_count": len(chunk.get("content", "")),
                        "course_id": course_id,
                        "chunk_type": chunk.get("chunk_type", metadata.get("method", "unknown")),
                        
                        # Source information with fallbacks
                        "source_documents": source_documents,
                        "document_types": document_types,
                        "cluster_id": str(cluster_info.get("cluster_id", "unknown")),
                        "cluster_size": max(1, int(cluster_info.get("cluster_size", 1))),
                        
                        # Content segments for citation (validated)
                        "content_segments": content_segments,
                        
                        # Additional metadata with validation
                        "upload_order": metadata.get("upload_order") if isinstance(metadata.get("upload_order"), (int, float)) else None,
                        "page_numbers": page_numbers,
                        
                        # Legacy support (always provide a fallback)
                        "source": source_documents[0] if source_documents else "unknown"
                    }
                    
                    # Clean up None values and empty lists
                    chunk_meta = {k: v for k, v in chunk_meta.items() if v is not None and v != [] and v != ""}
                    chunk_metadata.append(chunk_meta)
                    
                except Exception as e:
                    # Fallback metadata if anything fails
                    print(f"[error] Failed to extract metadata for chunk {i}, using fallback: {e}")
                    chunk_metadata.append({
                        "chunk_id": i,
                        "char_count": len(chunk.get("content", "")),
                        "course_id": course_id,
                        "chunk_type": "unknown",
                        "source_documents": ["unknown"],
                        "document_types": ["unknown"],
                        "source": "unknown"
                    })
            await vector_db.store_chunks(chunk_texts, chunk_metadata)
            set_progress(progress_id, 30, "Stored chunks in vector DB")
            
            # PERFORMANCE OPTIMIZATION: Warm preference cache to avoid 30+ redundant calls
            if user_preference_context.get("preferences"):
                print(f"\n🔥 PERFORMANCE OPTIMIZATION: Warming preference cache...")
                set_progress(progress_id, 32, "Optimizing preference processing")
                try:
                    await vector_db.warm_preference_cache(
                        user_preferences=user_preference_context["preferences"],
                        structural_map=all_structural_maps[0] if all_structural_maps else None
                    )
                    print(f"✅ Preference cache warmed - will eliminate 20+ minutes of redundant processing")
                except Exception as e:
                    print(f"⚠️  Preference cache warming failed (fallback to normal processing): {e}")
            else:
                print(f"ℹ️  No user preferences to cache - skipping cache warming")
            
            # === PHASE 3: STRUCTURE EXTRACTION ===
            set_progress(progress_id, 40, "Extracting course structure")
            print(f"\n🔍 PHASE 3: Structure Extraction")
            print(f"📋 Document size: {len(chunks)} chunks (~{sum(len(chunk) for chunk in chunks):,} chars)")
            
            # Use Gemini 2.5 Pro's large context window to process the full document
            print(f"📋 Using full document with {len(chunks)} semantic chunks for Gemini 2.5 Pro analysis")
            
            # Extract content from semantic chunks
            chunk_contents = [chunk["content"] if isinstance(chunk, dict) else chunk for chunk in chunks]
            
            print(f"📋 Using generate_structure_from_chunks function with {len(chunk_contents)} chunks")
            
            # Use the dedicated structure generation function with pre-analyzed preferences
            structure = await generate_structure_from_chunks(
                chunk_contents, 
                llm_logger,
                source_metadata=chunk_metadata,
                user_preference_context=user_preference_context  # Pass the complete preference context
            )
            
            total_sections = len(structure["sections"])
            total_subsections = sum(len(s["subsections"]) for s in structure["sections"])
            
            print(f"📋 Structure extracted:")
            print(f"    Course: {structure['course_title']}")
            print(f"    Sections: {total_sections}")
            print(f"    Subsections: {total_subsections}")
            
            if total_subsections == 0:
                set_progress(progress_id, 100, "Error: No course structure.", error="No course structure could be extracted from the documents.")
                raise HTTPException(status_code=400, detail="No course structure could be extracted from the documents.")
            
            # === PHASE 4: CONTENT GENERATION (OPTIMIZED PARALLELIZATION) ===
            set_progress(progress_id, 60, "Generating lesson content")
            print(f"\n📝 PHASE 4: Content Generation (Vector-Enhanced)")
    
            BATCH_SIZE = 1  # Keep at 1 for optimal granularity and progress tracking
            
            # OPTIMIZATION: Conservative increase in concurrency for better performance
            # Claude-4-Sonnet has higher rate limits than GPT models
            content_model = MODEL_CONFIG.get("content_generation", "claude-4-sonnet-20250514")
            
            # STRESS TEST: Remove ALL concurrency limits!
            content_semaphore = asyncio.Semaphore(10)  # Essentially unlimited
            print(f"🔥 STRESS TEST MODE: Using {content_model} with UNLIMITED concurrency!")
            print(f"⚡ WARNING: This may hit API rate limits - monitoring required")
    
            # Calculate total batches for accurate progress tracking
            total_subsections = sum(len(s["subsections"]) for s in structure["sections"])
            total_batches = sum(math.ceil(len(s["subsections"]) / BATCH_SIZE) for s in structure["sections"])
            completed_batches = 0
            
            # Define query optimization semaphore before logging
            query_optimization_semaphore = asyncio.Semaphore(20)  # STRESS TEST: Much higher query optimization concurrency
            
            logging.info(f"🔥 STRESS TEST Content Generation Setup:")
            logging.info(f"  Primary model: {content_model}")
            logging.info(f"  Total subsections: {total_subsections}")
            logging.info(f"  Total batches: {total_batches}")
            logging.info(f"  Batch size: {BATCH_SIZE}")
            logging.info(f"  Content concurrency: {content_semaphore._value} (UNLIMITED)")
            logging.info(f"  Query concurrency: {query_optimization_semaphore._value}")
            logging.info(f"  Document concurrency: {structure_mapping_semaphore._value}")
            logging.info(f"  ⚡ WARNING: Potential 50x+ speedup - may hit API limits!")
            
            print(f"📊 Will process {total_subsections} subsections in {total_batches} batches with {content_semaphore._value} concurrent workers")
            
            # OPTIMIZATION: Pre-generate all query optimizations in parallel
            print(f"🔍 Pre-optimizing vector search queries for all {total_subsections} subsections...")
            
            async def optimize_subsection_query(section, subsection, section_idx, subsection_idx):
                """Pre-optimize a single subsection's query"""
                async with query_optimization_semaphore:
                    try:
                        enhanced_query = await _create_focused_query(
                            section_title=section.get('section_title', section.get('title', '')),
                            subsection_title=subsection.get('subsection_title', subsection.get('title', '')),
                            key_terms=subsection.get('key_terms_for_retrieval', []),
                            content_type=subsection.get('suggested_content_type', 'Explanatory Text')
                        )
                        return {
                            "section_idx": section_idx,
                            "subsection_idx": subsection_idx,
                            "enhanced_query": enhanced_query,
                            "content_type": subsection.get('suggested_content_type', 'Explanatory Text')
                        }
                    except Exception as e:
                        logging.warning(f"Query optimization failed for {section_idx}.{subsection_idx}: {e}")
                        # Fallback to basic query
                        subsection_title = subsection.get('subsection_title', subsection.get('title', ''))
                        return {
                            "section_idx": section_idx,
                            "subsection_idx": subsection_idx,
                            "enhanced_query": subsection_title,  # Simple fallback
                            "content_type": subsection.get('suggested_content_type', 'Explanatory Text')
                        }
            
            # Create all query optimization tasks
            query_tasks = []
            for section_idx, section in enumerate(structure["sections"]):
                for subsection_idx, subsection in enumerate(section.get("subsections", [])):
                    task = optimize_subsection_query(section, subsection, section_idx, subsection_idx)
                    query_tasks.append(task)
            
            # Execute all query optimizations concurrently
            if query_tasks:
                set_progress(progress_id, 58, f"Optimizing {len(query_tasks)} search queries")
                optimized_queries = await asyncio.gather(*query_tasks, return_exceptions=True)
                
                # Build query lookup dictionary
                query_lookup = {}
                successful_optimizations = 0
                for result in optimized_queries:
                    if isinstance(result, Exception):
                        logging.error(f"Query optimization exception: {result}")
                        continue
                    if result:
                        key = f"{result['section_idx']}.{result['subsection_idx']}"
                        query_lookup[key] = result
                        successful_optimizations += 1
                
                print(f"✅ Pre-optimized {successful_optimizations}/{len(query_tasks)} queries in parallel")
                logging.info(f"📊 Query optimization: {successful_optimizations}/{len(query_tasks)} successful")
            
            set_progress(progress_id, 60, "Starting parallel content generation")
    
            async def generate_subsection_content_batch(section, batch, section_idx, batch_start):
                nonlocal completed_batches, all_structural_maps
                batch_id = f"{section_idx+1}.{batch_start+1}"
                
                logging.info(f"🔄 Starting batch {batch_id}: {batch[0]['title']}")
                
                async with content_semaphore:
                    try:
                        logging.info(f"✅ Acquired semaphore for batch {batch_id}")
                        print(f"  🔍 [{section_idx+1}] Generating content for subsection: {batch[0]['title']}")
                        
                        subsection = batch[0]  # Since BATCH_SIZE = 1
                        subsection_idx = batch_start  # Current subsection index
                        
                        # OPTIMIZED: Use pre-optimized query from batch processing
                        query_key = f"{section_idx}.{subsection_idx}"
                        if query_key in query_lookup:
                            # Use pre-optimized query (much faster!)
                            enhanced_query = query_lookup[query_key]["enhanced_query"]
                            content_type = query_lookup[query_key]["content_type"]
                            print(f"    ⚡ Using pre-optimized query: '{enhanced_query}' (content type: {content_type})")
                        else:
                            # Fallback to on-the-fly optimization (should be rare)
                            print(f"    ⚠️  Query not pre-optimized, generating on-the-fly...")
                            enhanced_query = await _create_focused_query(
                                section_title=section.get('section_title', section.get('title', '')),
                                subsection_title=subsection.get('subsection_title', subsection.get('title', '')),
                                key_terms=subsection.get('key_terms_for_retrieval', []),
                                content_type=subsection.get('suggested_content_type', 'Explanatory Text')
                            )
                            content_type = subsection.get('suggested_content_type', 'Explanatory Text')
                        
                        # Content-type aware retrieval count
                        if content_type in ['Worked Example', 'Case Study']:
                            top_k = 7  # More context needed for examples
                        elif content_type in ['Definition', 'Summary']:
                            top_k = 3  # Less context needed for definitions
                        else:
                            top_k = 5  # Default for explanatory text
                        
                        key_terms = subsection.get('key_terms_for_retrieval', [])
                        logging.info(f"📄 Batch {batch_id} using query: '{enhanced_query}' with {len(key_terms)} expert key terms")
                        
                        # Use generalized preferences for ranking
                        user_preferences_for_ranking = None
                        
                        if user_preference_context.get("preferences"):
                            # Use the generalized preferences directly
                            user_preferences_for_ranking = user_preference_context["preferences"]
                            print(f"🎯 Applying {len(user_preferences_for_ranking)} generalized preferences")
                        
                        # Use Query Rewriting approach for better constraint handling
                        if sanitized_instructions and sanitized_instructions.strip():
                            # Use the new Query Rewriting approach for comprehensive constraint handling
                            # Pass primary structural map for document type classification
                            primary_structural_map = all_structural_maps[0] if all_structural_maps else None
                            relevant_chunk_data = await vector_db.query_with_rewritten_queries(
                                base_query=enhanced_query,
                                user_instructions=sanitized_instructions,
                                top_k=top_k,
                                available_sources=available_sources,
                                available_doc_types=available_doc_types,
                                source_metadata=source_metadata_for_preferences,
                                structural_map=primary_structural_map,
                                parsed_preferences=user_preferences_for_ranking  # Pass pre-parsed preferences
                            )
                        else:
                            # Fallback to traditional search when no constraints
                            # Pass primary structural map as fallback for document type
                            primary_structural_map = all_structural_maps[0] if all_structural_maps else None
                            relevant_chunk_data = await vector_db.query_source_aware_chunks(
                                enhanced_query, 
                                top_k=top_k,
                                source_filters=None,
                                user_preferences=user_preferences_for_ranking,
                                structural_map=primary_structural_map
                            )
                        
                        # Note: relevant_chunk_data now contains rich source metadata
                        
                        batch_context = ""
                        source_metadata_summary = []
                        if relevant_chunk_data:
                            # Content-type aware context length optimization (increased for better multi-source coverage)
                            if content_type in ['Worked Example', 'Case Study']:
                                max_context = 10000  # More context needed for examples
                            elif content_type in ['Definition', 'Summary']:
                                max_context = 5000   # Increased from 4k to 5k for better coverage
                            else:
                                max_context = 9000   # Increased from 7k to 9k for multi-source representation
                            
                            # Create source-aware context with intelligent balancing
                            context_segments = []
                            source_chunks = {}  # Group chunks by source for balanced representation
                            
                            for chunk_data in relevant_chunk_data:
                                content = chunk_data["content"]
                                sources = chunk_data.get("source_documents", ["unknown"])
                                doc_types = chunk_data.get("document_types", ["unknown"])
                                primary_source = sources[0] if sources else "unknown"
                                
                                # Group chunks by primary source
                                if primary_source not in source_chunks:
                                    source_chunks[primary_source] = []
                                source_chunks[primary_source].append({
                                    "content": content,
                                    "sources": sources,
                                    "doc_types": doc_types,
                                    "similarity_score": chunk_data.get("similarity_score", 0)
                                })
                                
                                # Add to metadata summary for prompt context
                                source_info = {
                                    "sources": sources,
                                    "document_types": doc_types,
                                    "similarity_score": chunk_data.get("similarity_score", 0)
                                }
                                if source_info not in source_metadata_summary:
                                    source_metadata_summary.append(source_info)
                            
                            # Balanced context assembly: allocate space proportionally across sources
                            if len(source_chunks) > 1:
                                # Calculate proportional space allocation
                                space_per_source = max_context // len(source_chunks)
                                remaining_space = max_context
                                balanced_segments = []
                                
                                # Sort sources by their best similarity score
                                sorted_sources = sorted(source_chunks.items(), 
                                                      key=lambda x: max(chunk["similarity_score"] for chunk in x[1]), 
                                                      reverse=True)
                                
                                for source_name, chunks in sorted_sources:
                                    if remaining_space <= 0:
                                        break
                                        
                                    # Allocate space for this source (minimum 800 chars to ensure meaningful representation)
                                    allocated_space = min(space_per_source, remaining_space, 
                                                        max(800, remaining_space // max(1, len(source_chunks) - len(balanced_segments))))
                                    
                                    # Add chunks from this source until space is used
                                    source_content = []
                                    current_length = 0
                                    
                                    for chunk in chunks:
                                        chunk_content = chunk["content"]
                                        if current_length + len(chunk_content) + 1 <= allocated_space:  # +1 for space
                                            source_content.append(chunk_content)
                                            current_length += len(chunk_content) + 1
                                        else:
                                            # Truncate the last chunk to fit
                                            remaining_chunk_space = allocated_space - current_length - 1
                                            if remaining_chunk_space > 200:  # Only add if meaningful content can fit
                                                source_content.append(chunk_content[:remaining_chunk_space])
                                            break
                                    
                                    if source_content:
                                        balanced_segments.extend(source_content)
                                        remaining_space -= current_length
                                
                                batch_context = ' '.join(balanced_segments)
                            else:
                                # Single source: use original method
                                for chunk_data in relevant_chunk_data:
                                    context_segments.append(chunk_data["content"])
                                batch_context = ' '.join(context_segments)[:max_context]
                            
                            # Source summary for logging and debugging
                            unique_sources = set()
                            unique_doc_types = set()
                            for meta in source_metadata_summary:
                                unique_sources.update(meta["sources"])
                                unique_doc_types.update(meta["document_types"])
                            
                            print(f"    ✅ Found source-aware context: {len(batch_context):,} chars from {len(unique_sources)} sources")
                            print(f"    📄 Sources: {list(unique_sources)[:3]}{'...' if len(unique_sources) > 3 else ''}")
                            print(f"    📄 Document types: {list(unique_doc_types)}")
                            print(f"    🎯 Context preview: {batch_context[:200]}...")
                            
                            # Post-filter diversity validation
                            if len(unique_sources) == 1 and len(relevant_chunk_data) > 1:
                                print(f"    ⚠️  Diversity Warning: Only 1 source used despite {len(relevant_chunk_data)} chunks available")
                                logging.warning(f"📄 Batch {batch_id} diversity concern: Only 1 source ({list(unique_sources)[0]}) used from {len(relevant_chunk_data)} available chunks")
                            elif len(unique_sources) >= 2:
                                print(f"    ✅ Source diversity achieved: {len(unique_sources)} sources represented")
                                logging.info(f"📄 Batch {batch_id} good source diversity: {len(unique_sources)} sources represented")
                            
                            logging.info(f"📄 Batch {batch_id} source-aware context: {len(batch_context)} chars from {len(unique_sources)} sources, types: {list(unique_doc_types)}")
                        else:
                            print(f"    ⚠️  No relevant context found for enhanced query: '{enhanced_query}'")
                            logging.warning(f"⚠️  Batch {batch_id}: No relevant context found for enhanced query")
                        
                        # Enhanced pedagogical prompt for comprehensive content generation
                        model_for_content = MODEL_CONFIG["content_generation"]  # Using better model for main content
                        
                        # Build source context information for the prompt
                        source_context_info = ""
                        if source_metadata_summary:
                            source_context_info = "\n\n**SOURCE CONTEXT:**\n"
                            for i, meta in enumerate(source_metadata_summary[:5], 1):  # Limit to top 5 for prompt clarity
                                sources_str = ", ".join(meta["sources"][:2])  # Top 2 sources per chunk
                                doc_types_str = ", ".join(meta["document_types"][:2])  # Top 2 doc types
                                source_context_info += f"- Source {i}: {sources_str} ({doc_types_str}) - Relevance: {meta['similarity_score']:.2f}\n"
                        
                        # Add learning preferences if available (generalized)
                        learning_preference_info = ""
                        if user_preference_context.get("preferences"):
                            user_prefs = user_preference_context["preferences"]
                            if user_prefs:
                                learning_preference_info = "\n\n**LEARNING PREFERENCES:**\n"
                                for pref in user_prefs:
                                    action_desc = "Focus on" if pref.action.value == "include" else f"{pref.action.value.title()}"
                                    learning_preference_info += f"- {action_desc} {pref.preference_type}: {', '.join(pref.target_values)}\n"
                        
                        # Generate comprehensive content with quiz and flashcards
                        combined_prompt = f"""
                        You are a SKILLED UNIVERSITY INSTRUCTOR teaching young adults (18-25 years old). Your students appreciate clear, direct explanations without condescending language.
    
                        Your teaching approach:
                        - Explain concepts clearly and directly, respecting your students' intelligence
                        - Build understanding systematically without assuming extensive prior knowledge
                        - Balance accessible language with proper academic terminology
                        - Use relevant examples that connect to real-world applications
                        - Provide explanations that prepare students for academic success
                        {learning_preference_info}
                        **LESSON DETAILS:**
                        Title: {subsection['title']}
                        Guidelines: {subsection.get('guidelines', 'Create informative content')}
                        Content Type: {content_type}
                        Transitional Hook: {subsection.get('transitional_hook', 'Begin this lesson by building upon previous concepts.')}
                        Key Concepts to Address: {', '.join(subsection.get('critical_questions_to_answer', []))}
                        Enhancement Suggestions: {subsection.get('enhancement_suggestions', [])}
                        Assessment Prompts: {subsection.get('assessment_prompts', [])}
                        {source_context_info}
                        **SOURCE MATERIALS:**
                        The following content has been retrieved from the source documents. Create a comprehensive walkthrough that a student could follow along with while reading the original material.
                        
                        {batch_context}
    
                        **YOUR TEACHING APPROACH:**
                        
                        1. ESTABLISH CONTEXT AND RELEVANCE
                           - Begin with why this topic is important in the field
                           - Connect to broader concepts or real-world applications
                           - Set clear learning objectives for this section
                        
                        2. STRUCTURED EXPLANATION
                           - Present concepts in logical sequence
                           - Introduce terminology naturally within context
                           - Explain the reasoning behind key principles
                           - Use concrete examples to illustrate abstract concepts
                        
                        3. BALANCED PRESENTATION
                           - Use clear, direct language without being overly simple
                           - Include formal terminology with appropriate context
                           - Maintain an academic tone suitable for university students
                           - Avoid patronizing phrases or overly casual expressions
                        
                        4. FOCUSED COVERAGE (TARGET: ~1000 WORDS)
                           - Cover essential concepts thoroughly but concisely
                           - Focus on the most important aspects from the source material
                           - Include key processes, principles, or methods
                           - Address common misconceptions or difficult points
                        
                        5. CLEAR STRUCTURE AND FLOW
                           - Use logical transitions between concepts
                           - Build complexity gradually
                           - Ensure each paragraph serves a clear purpose
                           - Conclude with key takeaways or connections to broader topics
    
                        Return your response as a JSON object with this structure:
    
                        {{
                        "content": "## {subsection['title']}\n\n[Your clear, focused explanation targeting ~1000 words. Written for university students with an appropriate academic tone.]",
                        "quiz": [
                            {{
                            "question": "[Test-style question that checks deep understanding]",
                            "options": ["Option content without A). prefix", "Option content without B). prefix", "Option content without C). prefix", "Option content without D). prefix"],
                            "answer": "[Exact option content that matches one of the options above]",
                            "explanations": {{
                                "[Option content]": "[Specific explanation of why this option is correct/incorrect with clear reasoning]",
                                "[Option content]": "[Specific explanation of why this option is correct/incorrect with clear reasoning]",
                                "[Option content]": "[Specific explanation of why this option is correct/incorrect with clear reasoning]",
                                "[Option content]": "[Specific explanation of why this option is correct/incorrect with clear reasoning]"
                            }}
                            }},
                            {{
                            "question": "[Another test-style question checking application of concepts]",
                            "options": ["Option content", "Option content", "Option content", "Option content"],
                            "answer": "[Exact matching option content]",
                            "explanations": {{
                                "[Option content]": "[Detailed explanation with specific reasoning, not generic 'refer to content' messages]",
                                "[Option content]": "[Detailed explanation with specific reasoning, not generic 'refer to content' messages]",
                                "[Option content]": "[Detailed explanation with specific reasoning, not generic 'refer to content' messages]",
                                "[Option content]": "[Detailed explanation with specific reasoning, not generic 'refer to content' messages]"
                            }}
                            }}
                        ],
                        "flashcards": [
                            {{
                            "term": "[Key concept or term]",
                            "definition": "[Clear explanation that includes both simple language and formal definition]"
                            }}
                        ]
                        }}
    
                        **QUALITY STANDARDS:**
                        - Content should be approximately 1000 words (4000-5000 characters) - COMPLETE the full explanation
                        - Write with appropriate academic tone for university students
                        - Cover essential concepts clearly and thoroughly within the word limit
                        - Use CONSISTENT citation format wrapped in HTML-style tags: <cite>[SOURCE:filename:page]</cite>
                        - Example: "The process involves three steps <cite>[SOURCE:textbook.pdf:45]</cite>."
                        - Maintain professional tone - avoid casual transitions like "Welcome back" or "Today we turn our attention"
                        - Start directly with the topic without unnecessary introductions
                        - If source materials are somewhat related but not perfectly aligned, extract and adapt relevant concepts
                        - NEVER refuse to generate content - always provide educational value based on available materials
                        - Ensure students understand key concepts and their applications
                        - All JSON must be properly formatted with escaped quotes (\") and newlines (\\n)
                        
                        **FORMATTING REQUIREMENTS:**
                        - Mathematical expressions: Use code blocks with backticks, NOT LaTeX (e.g., `F = ma` or `v = d/t`)
                        - Tables: Use proper markdown table format with | separators and alignment
                        - Bullet points: Use standard markdown format with - or * (ensure proper spacing)
                        - Worked examples: Format clearly with step-by-step breakdown, use code blocks for equations
                        - NO casual transitions like "Welcome back", "Today we turn our attention", "Let's explore"
                        - Start lessons directly with the core concept or definition
                        
                        **SUBJECT-SPECIFIC ADAPTATIONS:**
                        - For mathematical/technical subjects: Include step-by-step derivations and calculations
                        - For conceptual subjects: Use analogies, case studies, and thought experiments
                        - For practical subjects: Include procedures, best practices, and common pitfalls
                        - For theoretical subjects: Build from first principles, show logical connections
                        
                        **LEARNING APPROACH GUIDELINES (if specified above):**
                        - visual: Use descriptive language for diagrams, include conceptual visualizations, break down complex ideas visually
                        - practical: Focus on real-world applications, hands-on examples, "how-to" content, actionable insights
                        - theoretical: Emphasize concepts, principles, formal definitions, mathematical foundations, abstract reasoning
                        - comprehensive: Cover all aspects thoroughly, include edge cases, provide exhaustive explanations
                        - focused: Be concise and direct, avoid tangents, get to the point quickly, prioritize key concepts
                        
                        Remember: Present information clearly and systematically. Focus on understanding and application within the word limit.
                        """
                        
                        full_response = await call_llm_async_with_retry(
                            model_for_content, combined_prompt, "json_object", max_retries=2, llm_logger=llm_logger, schema_type="content")
                        
                        # Parse the comprehensive response
                        try:
                            # With function calling (schema_type="content"), the response is already JSON
                            # but returned as a JSON string, so we need to parse it once
                            parsed_response = json.loads(full_response)
                            
                            # Extract and validate content
                            content = parsed_response.get("content", "")
                            logging.info(f"📄 Batch {batch_id} content validation - Length: {len(content) if content else 0} chars, Stripped length: {len(content.strip()) if content else 0} chars")
                            logging.debug(f"📄 Batch {batch_id} content preview: {content[:200] if content else 'None'}...")
                            
                            if content and len(content.strip()) > 50:
                                logging.info(f"📄 Batch {batch_id} content passed first validation, sending to validate_and_clean_content")
                                subsection["content"] = validate_and_clean_content(content, subsection["title"])
                            else:
                                logging.warning(f"📄 Batch {batch_id} content failed first validation, using fallback. Content: {repr(content)}")
                                subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated from the available materials. Please refer to the original course materials for more information."
                            
                            # Extract and validate quiz
                            quiz_data = parsed_response.get("quiz", [])
                            subsection["quiz"] = validate_and_clean_quiz(quiz_data, subsection["title"])
                            
                            # Extract and validate flashcards
                            flashcards_data = parsed_response.get("flashcards", [])
                            used_terms = set()  # Track terms to avoid duplicates
                            subsection["flashcards"] = validate_and_clean_flashcards(flashcards_data, used_terms)
                            
                            print(f"    ✅ Generated: content ({len(content)} chars), {len(subsection['quiz'])} quiz questions, {len(subsection['flashcards'])} flashcards")
                            
                            # Save generated content to text file for easy VS Code access
                            try:
                                import os
                                from datetime import datetime
                                
                                logs_dir = "logs"
                                if not os.path.exists(logs_dir):
                                    os.makedirs(logs_dir)
                                
                                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                                content_filename = f"{logs_dir}/content_generation_{batch_id}_{timestamp}.txt"
                                
                                with open(content_filename, 'w', encoding='utf-8') as f:
                                    f.write(f"GENERATED CONTENT - Batch {batch_id}\n")
                                    f.write(f"Timestamp: {datetime.now().isoformat()}\n")
                                    f.write(f"Subsection: {subsection['title']}\n")
                                    f.write(f"Content Type: {content_type}\n")
                                    f.write(f"Sources Used: {list(unique_sources)}\n")
                                    f.write("=" * 80 + "\n\n")
                                    f.write(subsection["content"])
                                    f.write("\n\n" + "=" * 80 + "\n")
                                    f.write("QUIZ QUESTIONS:\n")
                                    for i, q in enumerate(subsection["quiz"], 1):
                                        f.write(f"{i}. {q.get('question', 'N/A')}\n")
                                    f.write("\nFLASHCARDS:\n")
                                    for i, fc in enumerate(subsection["flashcards"], 1):
                                        f.write(f"{i}. {fc.get('term', 'N/A')}: {fc.get('definition', 'N/A')}\n")
                                
                                print(f"    📝 Content saved to: {content_filename}")
                            except Exception as file_error:
                                print(f"    ⚠️  Failed to save content file: {file_error}")
                                logging.warning(f"Failed to save content file for batch {batch_id}: {file_error}")
                            
                        except json.JSONDecodeError as e:
                            print(f"    ❌ JSON parsing failed: {e}")
                            logging.error(f"❌ Batch {batch_id} JSON parsing failed: {e}")
                            
                            # Fallback to text-only content
                            subsection["content"] = validate_and_clean_content(full_response, subsection["title"])
                            subsection["quiz"] = []
                            subsection["flashcards"] = []
                        
                        completed_batches += 1
                        progress = 60 + (completed_batches / total_batches) * 35  # Progress from 60% to 95%
                        set_progress(progress_id, int(progress), f"Generated content for {completed_batches}/{total_batches} subsections")
                        
                        logging.info(f"✅ Completed batch {batch_id}")
                        
                    except Exception as e:
                        logging.error(f"❌ Error in batch {batch_id}: {e}")
                        # Continue with empty content rather than failing
                        subsection["content"] = f"## {subsection['title']}\n\nContent generation failed. Please refer to source materials."
                        subsection["quiz"] = []
                        subsection["flashcards"] = []
    
            tasks = []
            for section_idx, section in enumerate(structure["sections"]):
                subsections = section.get("subsections", [])
                for i in range(0, len(subsections), BATCH_SIZE):
                    batch = subsections[i:i+BATCH_SIZE]
                    task = generate_subsection_content_batch(section, batch, section_idx, i)
                    tasks.append(task)
            
            await asyncio.gather(*tasks)
            
            # === PHASE 5: FINALIZATION ===
            set_progress(progress_id, 95, "Finalizing course")
            print(f"\n✅ PHASE 5: Course Finalization")
            
            # Save the course with user association
            print(f"🚀 [COURSE CREATION] Saving course with user_id: {user_id}")
            print(f"🚀 [COURSE CREATION] Course title: {structure.get('course_title', 'Unknown')}")
            
            from services.course_service import create_course_from_data_async
            from middleware.auth_middleware import get_user_id_from_request  # ensure imported
            course_id = await create_course_from_data_async(structure, user_id or "default_user", jwt=user_jwt)
            
            print(f"🚀 [COURSE CREATION] Course saved with ID: {course_id}")
            
            # Immediate verification
            from services.progress_service import get_user_course
            verification = get_user_course(user_id, course_id)
            if verification:
                print(f"✅ [COURSE CREATION] Verification successful: Course {course_id} belongs to user {user_id}")
                print(f"✅ [COURSE CREATION] Course title in DB: {verification.get('title', 'No title')}")
            else:
                print(f"❌ [COURSE CREATION] Verification failed: Course {course_id} not found for user {user_id}")
                # Check if it exists for any user
                from services.progress_service import load_courses
                all_courses = load_courses()
                if course_id in all_courses.get("courses", {}):
                    actual_user = all_courses["courses"][course_id].get("user_id", "unknown")
                    print(f"❌ [COURSE CREATION] Course exists but belongs to user: {actual_user}")
                else:
                    print(f"❌ [COURSE CREATION] Course does not exist in database at all")
            
            # Clean up vector database
            if vector_db:
                vector_db.cleanup()
            
            set_progress(progress_id, 100, "Course generation completed")
            
            execution_time = time.time() - start_time
            print(f"\n🎉 Course generation completed in {execution_time:.2f} seconds")
            
            # Log final preference usage summary
            if user_preference_context.get("preferences"):
                prefs = user_preference_context["preferences"]
                logging.info(f"🎯 Final preference usage summary:")
                logging.info(f"   Original instructions: {user_preference_context.get('original_instructions')}")
                logging.info(f"   Sanitized instructions: {user_preference_context.get('sanitized_instructions')}")
                logging.info(f"   Generalized preferences applied: {len(prefs)} preferences")
                for pref in prefs:
                    logging.info(f"     - {pref.preference_type} ({pref.action.value}): {pref.target_values}")
            
            # Print cost summary at the end
            print_cost_summary()
            
            return {
                "success": True,
                "course_id": course_id,
                "course_data": structure,
                "execution_time": execution_time,
                "preference_analysis": {
                    "generalized_preferences": len(user_preference_context.get("preferences", [])),
                    "preferences_applied": bool(user_preference_context.get("preferences"))
                } if user_preference_context.get("preferences") else None,
                "stats": {
                    "sections": len(structure["sections"]),
                    "subsections": sum(len(s["subsections"]) for s in structure["sections"]),
                    "total_chars": len(combined_text)
                }
            }
            
        except Exception as e:
            if vector_db:
                vector_db.cleanup()
            
            error_msg = str(e)
            set_progress(progress_id, 100, f"Error: {error_msg}", error=error_msg)
            logging.error(f"❌ Course generation failed: {e}")
            
            raise HTTPException(status_code=500, detail=error_msg)

@router.post("/api/generate-course")
async def generate_course(
    files: list[UploadFile] = File(..., alias="files"),
    progress_id: str = Form(""),
    file_priorities: Optional[str] = Form(None),
    user_instructions: Optional[str] = Form(None),
    user: dict = Depends(require_auth)
):
    """Generate course with cancellation support"""
    import asyncio
    
    try:
        user_id = user["user_id"]
        user_jwt = user.get("jwt")

        # Tester quota: 1 course per user
        from services.progress_service import count_user_courses_async
        existing_count = await count_user_courses_async(user_id, jwt=user_jwt)
        if existing_count >= 1:
            raise HTTPException(
                status_code=403,
                detail="Tester quota reached: each account can generate one course. Delete your existing course to create a new one."
            )

        # Create and register the cancellable task
        task = asyncio.create_task(_generate_course_task(
            files, progress_id, file_priorities, user_instructions, user_id, user_jwt
        ))
        register_task(progress_id, task)
        
        # Wait for completion or cancellation
        result = await task
        return result
        
    except asyncio.CancelledError:
        print(f"🛑 Course generation task cancelled for progress {progress_id}")
        set_progress(progress_id, 100, "Cancelled", error="Generation cancelled by user")
        return {"message": "Course generation cancelled", "course_id": None}
    finally:
        cleanup_task(progress_id)

@router.get("/api/courses")
async def list_courses(user: dict = Depends(require_auth)):
    """List courses belonging to the authenticated user"""
    from services.progress_service import get_user_courses_async
    user_id = user["user_id"]
    user_jwt = user.get("jwt")
    
    print(f"🔍 [DEBUG] Getting courses for user: {user_id}")
    print(f"🔍 [DEBUG] User data: {user}")
    
    user_courses = await get_user_courses_async(user_id, jwt=user_jwt)
    courses = user_courses.get("courses", {})
    
    print(f"🔍 [DEBUG] Found {len(courses)} courses for user {user_id}")
    for course_id, course_data in courses.items():
        title = course_data.get("title", "No title")
        print(f"🔍 [DEBUG]   - {course_id[:20]}... : {title}")
    
    return {"courses": list(courses.values())}

@router.get("/api/courses/gallery")
async def list_gallery_courses(user: dict = Depends(require_auth)):
    """List anonymized metadata for all courses (shared tester gallery)"""
    from services.progress_service import get_gallery_courses_async
    user_jwt = user.get("jwt")
    courses = await get_gallery_courses_async(jwt=user_jwt)
    return {"courses": courses}


@router.get("/api/courses/{course_id}")
async def get_course(course_id: str, user: dict = Depends(require_auth)):
    """Get a specific course by ID (any authenticated user can read, gallery-enabled)"""
    from services.progress_service import get_course_by_id_async

    user_jwt = user.get("jwt")
    course = await get_course_by_id_async(course_id, jwt=user_jwt)

    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    return {"course_data": course["data"]}


@router.delete("/api/courses/{course_id}")
async def delete_course(course_id: str, user: dict = Depends(require_auth)):
    """Delete a course by ID (user-specific)"""
    from services.progress_service import delete_user_course_async
    from services.vector_service import CourseVectorDB
    
    try:
        user_id = user["user_id"]
        user_jwt = user.get("jwt")
        success = await delete_user_course_async(user_id, course_id, jwt=user_jwt)

        if not success:
            raise HTTPException(status_code=404, detail="Course not found")
        
        # Clean up vector DB collection if it exists
        try:
            vector_db = CourseVectorDB(course_id)
            vector_db.cleanup()
            print(f"🧹 Cleaned up vector collection for course: {course_id}")
        except Exception as e:
            print(f"⚠️  Failed to cleanup vector collection: {e}")
        
        return {"message": "Course deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error deleting course {course_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete course")


@router.put("/api/courses/{course_id}/rename")
async def rename_course(course_id: str, title_update: dict, user: dict = Depends(require_auth)):
    """Rename a course by updating its title (user-specific)"""
    from services.progress_service import update_user_course_async
    
    try:
        user_id = user["user_id"]
        user_jwt = user.get("jwt")
        new_title = title_update.get("title", "").strip()
        if not new_title:
            raise HTTPException(status_code=400, detail="Title cannot be empty")

        # Update using user-specific course update function
        success = await update_user_course_async(user_id, course_id, {
            "title": new_title,
            "data.course_title": new_title  # Also update nested course title
        }, jwt=user_jwt)
        
        if not success:
            raise HTTPException(status_code=404, detail="Course not found")
        
        print(f"✅ Course {course_id} renamed to: {new_title} for user {user_id}")
        return {"message": "Course renamed successfully", "title": new_title}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error renaming course: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to rename course: {e}")

@router.post("/api/courses/{course_id}/sections/{section_idx}/subsections/{subsection_idx}/quiz")
async def submit_quiz_results(
    course_id: str,
    section_idx: int,
    subsection_idx: int,
    request: Request,
    user: dict = Depends(require_auth)
):
    """Submit quiz results for a specific subsection (user-specific)"""
    from services.progress_service import update_quiz_progress_async, get_user_course_async
    
    try:
        user_id = user["user_id"]
        user_jwt = user.get("jwt")
        request_data = await request.json()
        print(f"🎯 Quiz submission received:")
        print(f"  Course ID: {course_id}")
        print(f"  Section: {section_idx}")
        print(f"  Subsection: {subsection_idx}")
        print(f"  User ID: {user_id}")
        
        # Verify user owns this course
        course = await get_user_course_async(user_id, course_id, jwt=user_jwt)
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        
        quiz_results = request_data.get("quiz_results", [])
        
        print(f"  Quiz results: {quiz_results}")
        
        # Validate quiz results format
        for result in quiz_results:
            if not isinstance(result, dict) or "question_index" not in result or "selected_answer" not in result or "is_correct" not in result:
                print(f"❌ Invalid quiz result format: {result}")
                raise HTTPException(status_code=400, detail="Invalid quiz result format")
        
        print(f"✅ Quiz results validation passed")
        
        if not quiz_results:
            raise HTTPException(status_code=400, detail="No quiz results provided")
        
        # Update quiz progress using the existing service
        updated_progress = await update_quiz_progress_async(
            user_id, course_id, section_idx, subsection_idx, quiz_results
        )
        
        print(f"✅ Progress updated successfully")
        print(f"  Subsection competency: {updated_progress['sections'][str(section_idx)]['subsections'][str(subsection_idx)]['competency_score']}")
        print(f"  Section competency: {updated_progress['sections'][str(section_idx)]['competency_score']}")
        print(f"  Course competency: {updated_progress['competency_score']}")
        
        return {
            "message": "Quiz results submitted successfully",
            "subsection_competency": updated_progress["sections"][str(section_idx)]["subsections"][str(subsection_idx)]["competency_score"],
            "section_competency": updated_progress["sections"][str(section_idx)]["competency_score"],
            "course_competency": updated_progress["competency_score"]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error submitting quiz results: {e}")
        print(f"❌ Error type: {type(e).__name__}")
        import traceback
        traceback.print_exc()
        logging.error(f"Error submitting quiz results: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to submit quiz results")

@router.get("/api/courses/{course_id}/metadata-verification")
async def verify_course_metadata(course_id: str, user: dict = Depends(require_auth)):
    """Verify that course metadata is properly preserved and accessible (user-specific)"""
    from services.progress_service import get_user_course_async
    
    try:
        user_id = user["user_id"]
        user_jwt = user.get("jwt")
        course = await get_user_course_async(user_id, course_id, jwt=user_jwt)
        
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        
        course_data = course["data"]
        
        # Safely analyze metadata
        metadata_analysis = {
            "course_id": course_id,
            "sections_total": len(course_data.get("sections", [])),
            "sections_with_metadata": 0,
            "subsections_total": 0,
            "subsections_with_metadata": 0,
            "content_types": [],
            "enhancement_types": [],
            "sample_metadata": {}
        }
        
        for section_idx, section in enumerate(course_data.get("sections", [])):
            metadata_analysis["subsections_total"] += len(section.get("subsections", []))
            
            if section.get("metadata"):
                metadata_analysis["sections_with_metadata"] += 1
            
            for subsection_idx, subsection in enumerate(section.get("subsections", [])):
                if subsection.get("metadata"):
                    metadata_analysis["subsections_with_metadata"] += 1
                    
                    # Collect content types
                    content_type = subsection.get("metadata", {}).get("suggested_content_type")
                    if content_type and content_type not in metadata_analysis["content_types"]:
                        metadata_analysis["content_types"].append(content_type)
                    
                    # Collect enhancement types
                    enhancements = subsection.get("metadata", {}).get("enhancement_suggestions", [])
                    for enhancement in enhancements:
                        if isinstance(enhancement, dict) and enhancement.get("type"):
                            if enhancement["type"] not in metadata_analysis["enhancement_types"]:
                                metadata_analysis["enhancement_types"].append(enhancement["type"])
                    
                    # Sample metadata from first subsection with metadata
                    if not metadata_analysis["sample_metadata"]:
                        metadata_analysis["sample_metadata"] = {
                            "section_idx": section_idx,
                            "subsection_idx": subsection_idx,
                            "subsection_title": subsection.get("title", "Unknown"),
                            "metadata_fields": list(subsection.get("metadata", {}).keys())
                        }
        
        return {
            "status": "success",
            "analysis": metadata_analysis,
            "message": f"Found metadata in {metadata_analysis['subsections_with_metadata']}/{metadata_analysis['subsections_total']} subsections"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error verifying metadata for course {course_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to verify course metadata")

@router.get("/api/courses/{course_id}/progress")
async def get_course_progress(course_id: str, user: dict = Depends(require_auth)):
    """Get user progress for a specific course (user-specific)"""
    from services.progress_service import get_user_course_progress_async, get_user_course_async
    
    try:
        user_id = user["user_id"]
        user_jwt = user.get("jwt")
        
        # Verify user owns this course
        course = await get_user_course_async(user_id, course_id, jwt=user_jwt)
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        
        progress = await get_user_course_progress_async(user_id, course_id)
        return progress
    except Exception as e:
        logging.error(f"Error getting course progress: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get course progress: {str(e)}")

@router.get("/api/courses/{course_id}/sections/{section_idx}/subsections/{subsection_idx}/progress")
async def get_subsection_progress(course_id: str, section_idx: int, subsection_idx: int, user: dict = Depends(require_auth)):
    """Get user progress for a specific subsection (user-specific)"""
    from services.progress_service import get_user_subsection_progress_async, get_user_course_async
    
    try:
        user_id = user["user_id"]
        user_jwt = user.get("jwt")
        
        # Verify user owns this course
        course = await get_user_course_async(user_id, course_id, jwt=user_jwt)
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        
        progress = await get_user_subsection_progress_async(user_id, course_id, section_idx, subsection_idx)
        return progress
    except Exception as e:
        logging.error(f"Error getting subsection progress: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get subsection progress: {str(e)}")