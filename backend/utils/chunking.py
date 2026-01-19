import re
import asyncio
from typing import List, Dict, Any, Optional, Tuple
from semchunk.semchunk import chunk
from services.generalized_preferences import UserPreference

async def simple_chunk_text_for_storage(
    text: str, 
    elements: Optional[List[Dict[str, Any]]] = None,  # Keep for compatibility but not used
    source_filename: Optional[str] = None,
    source_metadata: Optional[Dict[str, Any]] = None,
    user_preferences: Optional[List[UserPreference]] = None,
    structural_map: Optional[Dict[str, Any]] = None,  # NEW: Structural map from structural mapper
    llm_logger=None  # Keep for compatibility but not used
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Simple, fast chunking that stores ALL chunks without preference filtering.
    Preferences are stored as metadata for query-time filtering.
    """
    # Improved semantic chunking with topic boundary detection
    try:
        # Smaller, more focused chunk sizes for better topic separation
        base_chunk_size = min(400, max(250, len(text) // 30))  # Reduced from 500-1000 to 250-400
        
        # Use semchunk for semantic splitting with sentence boundaries
        def token_counter(text: str) -> int:
            return len(text.split())
        
        # First pass: semantic chunking with smaller chunks
        initial_chunks = chunk(text, chunk_size=base_chunk_size, token_counter=token_counter, memoize=True)
        
        # Second pass: topic boundary detection and refinement
        chunks = _refine_chunks_with_topic_boundaries(initial_chunks, text)
    except Exception as e:
        print(f"⚠️ Semantic chunking failed: {e}, using improved fallback")
        # Improved fallback - topic-aware sentence splitting
        chunks = _fallback_topic_aware_chunking(text)
    
    # Create chunk objects with ALL necessary metadata (no filtering)
    chunk_objects = []
    for i, chunk_text in enumerate(chunks):
        if not chunk_text.strip():
            continue
            
        # Prepare metadata with source information  
        chunk_metadata = source_metadata.copy() if source_metadata else {}
        chunk_metadata["source_filename"] = source_filename
        
        # Determine chunk position for structural context
        chunk_position = text.find(chunk_text) if chunk_text in text else i * chunk_size
        
        # Get structural context for this chunk if structural map is available
        structural_context = {}
        if structural_map and structural_map.get("elements"):
            # Import here to avoid circular dependency
            from services.structural_mapper import structural_mapper
            structural_context = structural_mapper.find_containing_structures(
                chunk_position, structural_map
            )
        
        chunk_obj = {
            "content": chunk_text,
            "chunk_text": chunk_text,  # Legacy compatibility
            "text": chunk_text,        # Compatibility alias
            "chunk_id": f"{source_filename}_{i}" if source_filename else f"chunk_{i}",
            "position": chunk_position,
            "source_filename": source_filename,  # Keep for backward compatibility
            "metadata": chunk_metadata,
            
            # NEW: Store structural context for enhanced preference matching
            "structural_context": structural_context,
            
            # Store user preferences as metadata (for query-time filtering)
            "user_preferences": [
                {
                    "type": pref.preference_type,
                    "values": pref.target_values,
                    "action": pref.action.value,
                    "weight": pref.weight
                } for pref in (user_preferences or [])
            ] if user_preferences else []
        }
        chunk_objects.append(chunk_obj)
    
    # Create metadata summary
    metadata_summary = source_metadata.copy() if source_metadata else {}
    metadata_summary.update({
        "total_chunks": len(chunk_objects),
        "chunk_method": "simple_fast",
        "filtering_applied": False,
        "preferences_stored": len(user_preferences) if user_preferences else 0,
        "structural_elements_mapped": len(structural_map.get("elements", [])) if structural_map else 0,
        "has_structural_context": bool(structural_map and structural_map.get("elements"))
    })
    
    structural_info = ""
    if structural_map and structural_map.get("elements"):
        structural_info = f" with structural context from {len(structural_map.get('elements', []))} elements"
    
    print(f"✅ Created {len(chunk_objects)} chunks{structural_info} (no preference filtering - all content preserved)")
    return chunk_objects, metadata_summary


# Helper functions that may be needed by other parts of the system
def _detect_obvious_content_types(text: str) -> List[str]:
    """
    Fast regex screening for high-confidence content type detection.
    Only detects very obvious cases to minimize false positives.
    """
    content_types = []
    text_lower = text.lower()
    
    # Mathematical content (high confidence patterns)
    math_patterns = [
        r'\b(?:theorem|proof|equation|formula|derivative|integral)\b',
        r'\b(?:matrix|vector|algebra|calculus|geometry)\b',
        r'[∫∑∏∆∇]|[α-ωΑ-Ω]|\b(?:sin|cos|tan|log|ln)\b',
        r'\$[^$]+\$|\\[a-zA-Z]+\{',  # LaTeX math
        r'\b\d+\.\d+\b.*[=<>].*\b\d+\.\d+\b'  # Numerical equations
    ]
    
    if any(re.search(pattern, text_lower) for pattern in math_patterns):
        content_types.append("mathematical")
    
    # Code content (high confidence patterns)  
    code_patterns = [
        r'\b(?:function|class|def|import|return|if|else|for|while)\b',
        r'[{}();].*[{}();]',  # Multiple programming punctuation
        r'\b(?:int|string|bool|float|array|list|dict)\b',
        r'//.*|/\*.*\*/|#.*',  # Comments
        r'\b(?:print|console\.log|System\.out)\b'
    ]
    
    if any(re.search(pattern, text) for pattern in code_patterns):  # Case-sensitive for code
        content_types.append("programming")
    
    # Historical content
    history_patterns = [
        r'\b(?:\d{4}|\d{1,2}th century|ancient|medieval|renaissance)\b',
        r'\b(?:war|battle|revolution|empire|kingdom|dynasty)\b',
        r'\b(?:historical|historic|chronological|timeline)\b'
    ]
    
    if any(re.search(pattern, text_lower) for pattern in history_patterns):
        content_types.append("historical")
    
    return content_types


def _refine_chunks_with_topic_boundaries(initial_chunks: List[str], full_text: str) -> List[str]:
    """
    Refine chunks by detecting topic boundaries and preventing topic mixing.
    """
    if not initial_chunks:
        return []
    
    refined_chunks = []
    
    for chunk_text in initial_chunks:
        # Split chunk at strong topic boundaries
        topic_splits = _detect_topic_boundaries(chunk_text)
        
        if len(topic_splits) > 1:
            # Topic boundary detected - split the chunk
            for split in topic_splits:
                if len(split.strip()) > 50:  # Only keep meaningful splits
                    refined_chunks.append(split.strip())
        else:
            # No topic boundary - keep original chunk
            refined_chunks.append(chunk_text.strip())
    
    return [chunk for chunk in refined_chunks if chunk and len(chunk.strip()) > 30]


def _detect_topic_boundaries(text: str) -> List[str]:
    """
    Detect topic boundaries within a chunk using linguistic patterns.
    """
    # Topic transition indicators
    transition_patterns = [
        r'\n\n(?:Another|Additionally|Furthermore|Moreover|In contrast|However|On the other hand|Similarly|Meanwhile)',
        r'\n\n(?:\d+\.|\w+\.)\s+[A-Z]',  # Numbered/lettered sections
        r'\n\n[A-Z][^.!?]*(?:Process|Method|Approach|Theory|Concept|System|Component|Layer|Structure)',
        r'(?:In summary|To conclude|Finally|Lastly|Next|Subsequently)\s*[:,.]',
        r'\n\n(?:The|This)\s+(?:process|method|approach|concept|theory|system|component|structure|layer)',
    ]
    
    # Find strong topic boundaries
    boundaries = [0]  # Start of text
    
    for pattern in transition_patterns:
        import re
        matches = list(re.finditer(pattern, text, re.IGNORECASE))
        for match in matches:
            pos = match.start()
            # Ensure boundary is not too close to existing ones
            if not any(abs(pos - b) < 100 for b in boundaries):
                boundaries.append(pos)
    
    boundaries.append(len(text))  # End of text
    boundaries.sort()
    
    # Split text at boundaries
    splits = []
    for i in range(len(boundaries) - 1):
        start = boundaries[i]
        end = boundaries[i + 1]
        chunk_part = text[start:end].strip()
        if chunk_part:
            splits.append(chunk_part)
    
    return splits if len(splits) > 1 else [text]


def _fallback_topic_aware_chunking(text: str) -> List[str]:
    """
    Improved fallback chunking that considers topic boundaries.
    """
    # Split by paragraphs first
    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
    
    if not paragraphs:
        # No paragraphs - split by sentences
        sentences = [s.strip() for s in text.replace('. ', '.|').split('|') if s.strip()]
        return _group_sentences_by_topic(sentences)
    
    # Group paragraphs into topic-coherent chunks
    chunks = []
    current_chunk = ""
    max_chunk_size = 400  # Smaller than before
    
    for paragraph in paragraphs:
        # Check if adding this paragraph would exceed size or create topic mixing
        potential_chunk = (current_chunk + "\n\n" + paragraph) if current_chunk else paragraph
        
        if len(potential_chunk) > max_chunk_size and current_chunk:
            # Check for topic coherence before splitting
            if _paragraphs_have_topic_coherence(current_chunk, paragraph):
                # Topics are coherent - keep together even if large
                current_chunk = potential_chunk
                if len(current_chunk) > max_chunk_size * 1.5:  # Hard limit
                    chunks.append(current_chunk.strip())
                    current_chunk = ""
            else:
                # Topics diverge - split here
                chunks.append(current_chunk.strip())
                current_chunk = paragraph
        else:
            current_chunk = potential_chunk
    
    if current_chunk:
        chunks.append(current_chunk.strip())
    
    return [chunk for chunk in chunks if len(chunk.strip()) > 30]


def _group_sentences_by_topic(sentences: List[str]) -> List[str]:
    """
    Group sentences into topic-coherent chunks.
    """
    if not sentences:
        return []
    
    chunks = []
    current_chunk = ""
    max_chunk_size = 350
    
    for sentence in sentences:
        potential_chunk = (current_chunk + " " + sentence) if current_chunk else sentence
        
        if len(potential_chunk) > max_chunk_size and current_chunk:
            chunks.append(current_chunk.strip())
            current_chunk = sentence
        else:
            current_chunk = potential_chunk
    
    if current_chunk:
        chunks.append(current_chunk.strip())
    
    return chunks


def _paragraphs_have_topic_coherence(para1: str, para2: str) -> bool:
    """
    Simple heuristic to check if two paragraphs discuss the same topic.
    """
    # Extract key terms (nouns, technical terms)
    import re
    
    def extract_key_terms(text: str) -> set:
        # Simple extraction of potential technical terms and important nouns
        terms = set()
        
        # Technical terms (capitalized words, compound terms)
        tech_terms = re.findall(r'\b[A-Z][a-z]*(?:\s+[A-Z][a-z]*)*\b', text)
        terms.update(tech_terms)
        
        # Scientific/technical patterns
        sci_terms = re.findall(r'\b(?:process|system|method|theory|concept|structure|component|layer|mechanism|principle)\b', text, re.IGNORECASE)
        terms.update(sci_terms)
        
        # Domain-specific terms (longer words likely to be technical)
        long_terms = re.findall(r'\b\w{7,}\b', text.lower())
        terms.update(long_terms)
        
        return {term.lower() for term in terms if len(term) > 3}
    
    terms1 = extract_key_terms(para1)
    terms2 = extract_key_terms(para2)
    
    if not terms1 or not terms2:
        return True  # Default to coherent if no terms found
    
    # Calculate overlap
    overlap = len(terms1 & terms2)
    total_unique = len(terms1 | terms2)
    
    if total_unique == 0:
        return True
    
    coherence_ratio = overlap / total_unique
    return coherence_ratio > 0.3  # 30% term overlap indicates topic coherence


def _estimate_reading_difficulty(text: str) -> str:
    """
    Quick heuristic-based reading difficulty estimation.
    """
    # Simple metrics
    sentences = re.split(r'[.!?]+', text)
    words = text.split()
    
    if not sentences or not words:
        return "unknown"
    
    avg_sentence_length = len(words) / len(sentences)
    
    # Count complex indicators
    advanced_indicators = [
        r'\b(?:furthermore|nevertheless|consequently|therefore|moreover)\b',
        r'\b(?:hypothesis|analysis|synthesis|paradigm|methodology)\b',
        r'\b(?:comprehensive|sophisticated|intricate|profound)\b'
    ]
    
    intro_indicators = [
        r'\b(?:introduction|basic|simple|elementary|fundamental)\b',
        r'\b(?:what is|let\'s start|for example)\b',
        r'\b(?:easy|simple|straightforward|obvious)\b'
    ]
    
    text_lower = text.lower()
    advanced_score = sum(1 for pattern in advanced_indicators if re.search(pattern, text_lower))
    intro_score = sum(1 for pattern in intro_indicators if re.search(pattern, text_lower))
    
    # Simple heuristic
    if advanced_score >= 2 or avg_sentence_length > 25:
        return "advanced"
    elif intro_score >= 2 or avg_sentence_length < 15:
        return "introductory"
    else:
        return "intermediate"


async def parallel_chunk_documents(
    documents: List[Dict[str, Any]],
    user_preferences: Optional[List[UserPreference]] = None,
    max_concurrent: int = 5,
    llm_logger=None
) -> Tuple[List[Tuple[List[Dict[str, Any]], Dict[str, Any]]], List[str]]:
    """
    Process multiple documents in parallel for faster chunking.
    
    Args:
        documents: List of document data with 'text', 'filename', 'metadata', etc.
        user_preferences: User preferences for all documents
        max_concurrent: Maximum number of documents to process concurrently
        llm_logger: Logger for LLM operations
        
    Returns:
        Tuple of (successful_results, failed_filenames)
        - successful_results: List of (chunks, metadata) tuples
        - failed_filenames: List of filenames that failed processing
    """
    print(f"🚀 Starting parallel chunking of {len(documents)} documents (max concurrent: {max_concurrent})")
    
    # Create semaphore to limit concurrent processing
    semaphore = asyncio.Semaphore(max_concurrent)
    
    async def process_single_document(doc_data: Dict[str, Any]) -> Tuple[Optional[Tuple[List[Dict[str, Any]], Dict[str, Any]]], Optional[str]]:
        """Process a single document with semaphore control"""
        async with semaphore:
            try:
                print(f"   📄 Processing: {doc_data.get('filename', 'unknown')}")
                
                chunks, metadata = await simple_chunk_text_for_storage(
                    doc_data["text"], 
                    doc_data.get("elements", []), 
                    source_filename=doc_data.get("filename"),
                    source_metadata=doc_data.get("metadata", {}),
                    user_preferences=user_preferences,
                    structural_map=doc_data.get("structural_map"),
                    llm_logger=llm_logger
                )
                
                print(f"   ✅ Completed: {doc_data.get('filename', 'unknown')} ({len(chunks)} chunks)")
                return (chunks, metadata), None
                
            except Exception as e:
                filename = doc_data.get('filename', 'unknown')
                print(f"   ❌ Failed processing {filename}: {str(e)}")
                return None, filename
    
    # Execute all document processing tasks concurrently
    tasks = [process_single_document(doc) for doc in documents]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Separate successful results from failures
    successful_results = []
    failed_filenames = []
    
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            # Handle exceptions from gather
            filename = documents[i].get('filename', f'document_{i}')
            failed_filenames.append(filename)
            print(f"   ❌ Exception processing {filename}: {str(result)}")
        else:
            success_data, failed_filename = result
            if success_data:
                successful_results.append(success_data)
            if failed_filename:
                failed_filenames.append(failed_filename)
    
    print(f"🎯 Parallel chunking complete: {len(successful_results)} successful, {len(failed_filenames)} failed")
    return successful_results, failed_filenames