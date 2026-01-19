import re
import uuid
import torch
import chromadb
import os
import logging
import time
from typing import List, Dict, Optional, Any
from fastapi import HTTPException
from sentence_transformers import SentenceTransformer
from services.generalized_preferences import (
    UserPreference,
    PreferenceMatcher,
    MatchStrategy,
    PreferenceAction
)

# Try Mistral embeddings first, fallback to local model
try:
    from mistralai import Mistral
    if os.getenv("MISTRAL_API_KEY"):
        mistral_client = Mistral(api_key=os.getenv("MISTRAL_API_KEY"))
        print("✅ Mistral embeddings configured")
        EMBEDDING_METHOD = "mistral"
        EMBEDDING_DIMENSIONS = 1024  # Mistral-embed dimensions
        
        # Always initialize local model as fallback when using Mistral
        try:
            device = 'mps' if torch.backends.mps.is_available() else 'cpu'
            embedding_model = SentenceTransformer('all-MiniLM-L12-v2', device=device)
            print(f"✅ Local embedding model loaded as fallback on {device}")
        except Exception as e:
            print(f"❌ Failed to load fallback embedding model: {e}")
            embedding_model = None
    else:
        raise ImportError("MISTRAL_API_KEY not found")
except ImportError as e:
    print(f"⚠️  Mistral not available ({e}), falling back to local model")
    mistral_client = None
    EMBEDDING_METHOD = "local"
    EMBEDDING_DIMENSIONS = 384
    
    # Initialize local embedding model (fallback)
    try:
        device = 'mps' if torch.backends.mps.is_available() else 'cpu'
        embedding_model = SentenceTransformer('all-MiniLM-L12-v2', device=device)
        print(f"✅ Local embedding model loaded on {device}")
    except Exception as e:
        print(f"❌ Failed to load embedding model: {e}")
        embedding_model = None

# Initialize ChromaDB client
try:
    # Use persistent storage instead of in-memory
    chroma_client = chromadb.PersistentClient(path="./chroma_db")
    print("✅ ChromaDB client initialized successfully (persistent storage)")
except Exception as e:
    print(f"❌ Failed to initialize ChromaDB: {e}")
    chroma_client = None

# Set up logger for Query Rewriting
query_logger = logging.getLogger('query_rewriting')
query_logger.setLevel(logging.INFO)

# Global semaphore to limit concurrent Mistral API calls (prevents DNS overwhelm)
import asyncio
_mistral_api_semaphore = asyncio.Semaphore(10)  # Max 10 concurrent Mistral API calls (increased for performance)

def _count_tokens(text: str) -> int:
    """Estimate token count for text (conservative for embeddings: 1 token ≈ 4 characters)"""
    # Use conservative estimate to ensure we stay under limits
    # Mistral's tokenizer tends to create more tokens than GPT tokenizers
    return len(text) // 4

async def _mistral_embeddings_with_retry(mistral_client, texts, max_retries=3):
    """Call Mistral embeddings API with retry logic and concurrency limiting"""
    import time
    
    async with _mistral_api_semaphore:  # Limit concurrent Mistral API calls
        for attempt in range(max_retries):
            try:
                response = mistral_client.embeddings.create(
                    model="mistral-embed",
                    inputs=texts
                )
                return response
            except Exception as e:
                error_str = str(e).lower()
                is_network_error = any(keyword in error_str for keyword in [
                    'nodename nor servname', 'connection', 'timeout', 'dns', 'resolve'
                ])
                
                if attempt < max_retries - 1 and is_network_error:
                    wait_time = (2 ** attempt) + (time.time() % 1)  # Exponential backoff with jitter
                    print(f"   ⚠️  Network error (attempt {attempt + 1}/{max_retries}): {e}")
                    print(f"   ⏳ Retrying in {wait_time:.1f}s...")
                    await asyncio.sleep(wait_time)
                else:
                    raise e
        
        raise Exception(f"Mistral embeddings failed after {max_retries} attempts")

def _chunk_text_for_embedding(text: str, max_tokens: int = 450) -> List[str]:
    """Split text into chunks that fit within Mistral's 512 token per-input limit"""
    # Conservative estimation: 1 token ≈ 4 characters
    # Use 450 token limit to leave buffer for Mistral's 512 token per-input limit
    max_chars = max_tokens * 4
    
    if len(text) <= max_chars:
        return [text]
    
    # Split on sentences to maintain meaning
    sentences = text.split('. ')
    chunks = []
    current_chunk = ""
    
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
            
        # Add period back if it doesn't end with one
        if not sentence.endswith('.'):
            sentence += '.'
            
        # Check if adding this sentence exceeds limit
        potential_chunk = current_chunk + ' ' + sentence if current_chunk else sentence
        
        if len(potential_chunk) <= max_chars:
            current_chunk = potential_chunk
        else:
            # Save current chunk and start new one
            if current_chunk:
                chunks.append(current_chunk.strip())
            
            # Handle very long sentences
            if len(sentence) > max_chars:
                # Split long sentence by words
                words = sentence.split(' ')
                word_chunk = ""
                for word in words:
                    if len(word_chunk + ' ' + word) <= max_chars:
                        word_chunk = word_chunk + ' ' + word if word_chunk else word
                    else:
                        if word_chunk:
                            chunks.append(word_chunk.strip())
                        word_chunk = word
                if word_chunk:
                    chunks.append(word_chunk.strip())
                current_chunk = ""
            else:
                current_chunk = sentence
    
    if current_chunk:
        chunks.append(current_chunk.strip())
    
    return chunks

async def generate_embeddings(texts: List[str]) -> List[List[float]]:
    """Generate embeddings using Mistral or local model as fallback with token limit handling"""
    if not texts:
        return []
    
    try:
        if EMBEDDING_METHOD == "mistral" and mistral_client:
            # Check for texts that exceed token limits and chunk them
            processed_texts = []
            chunk_mappings = []  # Track which chunks belong to which original text
            
            for i, text in enumerate(texts):
                estimated_tokens = _count_tokens(text)
                if estimated_tokens > 450:  # Conservative limit below 512
                    print(f"⚠️  Text {i} has ~{estimated_tokens} tokens, chunking for embedding...")
                    chunks = _chunk_text_for_embedding(text, max_tokens=450)
                    # Log chunk sizes for debugging
                    for j, chunk in enumerate(chunks):
                        chunk_tokens = _count_tokens(chunk)
                        if chunk_tokens > 450:
                            print(f"   ⚠️ Chunk {j} still has ~{chunk_tokens} tokens!")
                    processed_texts.extend(chunks)
                    chunk_mappings.extend([i] * len(chunks))
                else:
                    processed_texts.append(text)
                    chunk_mappings.append(i)
            
            # Process in batches to avoid API limits
            # Mistral limits: max 512 texts per batch, max 16,384 total tokens per batch
            chunk_embeddings = []
            
            # Dynamic batch sizing based on token count
            current_batch = []
            current_batch_tokens = 0
            max_batch_tokens = 15000  # Conservative limit below 16,384
            max_batch_size = 500  # Below 512 limit
            
            for i, text in enumerate(processed_texts):
                text_tokens = _count_tokens(text)
                
                # Check if adding this text would exceed limits
                if (len(current_batch) >= max_batch_size or 
                    current_batch_tokens + text_tokens > max_batch_tokens) and current_batch:
                    # Process current batch with retry logic
                    print(f"   📦 Processing batch of {len(current_batch)} texts ({current_batch_tokens} tokens)...")
                    response = await _mistral_embeddings_with_retry(
                        mistral_client, current_batch
                    )
                    batch_embeddings = [item.embedding for item in response.data]
                    chunk_embeddings.extend(batch_embeddings)
                    
                    # Start new batch
                    current_batch = [text]
                    current_batch_tokens = text_tokens
                else:
                    # Add to current batch
                    current_batch.append(text)
                    current_batch_tokens += text_tokens
            
            # Process final batch with retry logic
            if current_batch:
                print(f"   📦 Processing final batch of {len(current_batch)} texts ({current_batch_tokens} tokens)...")
                response = await _mistral_embeddings_with_retry(
                    mistral_client, current_batch
                )
                batch_embeddings = [item.embedding for item in response.data]
                chunk_embeddings.extend(batch_embeddings)
            
            # Validate dimensions
            if chunk_embeddings and len(chunk_embeddings[0]) != EMBEDDING_DIMENSIONS:
                raise ValueError(f"Mistral embedding dimension mismatch: expected {EMBEDDING_DIMENSIONS}, got {len(chunk_embeddings[0])}")
            
            # Reconstruct embeddings for original texts
            final_embeddings = []
            for i in range(len(texts)):
                # Find all chunk embeddings for this original text
                relevant_embeddings = [emb for j, emb in enumerate(chunk_embeddings) if chunk_mappings[j] == i]
                
                if len(relevant_embeddings) == 1:
                    # Single chunk - use as is
                    final_embeddings.append(relevant_embeddings[0])
                else:
                    # Multiple chunks - average them
                    import numpy as np
                    averaged_embedding = np.mean(relevant_embeddings, axis=0).tolist()
                    final_embeddings.append(averaged_embedding)
            
            print(f"✅ Generated {len(final_embeddings)} Mistral embeddings ({EMBEDDING_DIMENSIONS}D)")
            if len(processed_texts) > len(texts):
                print(f"   📝 Chunked {len(processed_texts) - len(texts)} oversized texts")
            return final_embeddings
        
        elif EMBEDDING_METHOD == "local" and embedding_model:
            # Use local SentenceTransformers model
            embeddings = embedding_model.encode(texts).tolist()
            
            # Validate dimensions
            if embeddings and len(embeddings[0]) != EMBEDDING_DIMENSIONS:
                raise ValueError(f"Local embedding dimension mismatch: expected {EMBEDDING_DIMENSIONS}, got {len(embeddings[0])}")
            
            print(f"✅ Generated {len(embeddings)} local embeddings ({EMBEDDING_DIMENSIONS}D)")
            return embeddings
        
        else:
            raise Exception("No embedding model available")
            
    except Exception as e:
        print(f"❌ Embedding generation failed: {e}")
        if EMBEDDING_METHOD == "mistral":
            print("🔄 Falling back to local embeddings...")
            try:
                if embedding_model:
                    embeddings = embedding_model.encode(texts).tolist()
                    # Pad local embeddings (384D) to match Mistral dimensions (1024D)
                    if embeddings and len(embeddings[0]) == 384 and EMBEDDING_DIMENSIONS == 1024:
                        import numpy as np
                        padded_embeddings = []
                        for emb in embeddings:
                            # Pad with zeros to reach 1024 dimensions
                            padded = emb + [0.0] * (1024 - 384)
                            padded_embeddings.append(padded)
                        embeddings = padded_embeddings
                        print(f"✅ Fallback: Generated {len(embeddings)} local embeddings (padded to {EMBEDDING_DIMENSIONS}D)")
                    else:
                        print(f"✅ Fallback: Generated {len(embeddings)} local embeddings")
                    return embeddings
                else:
                    raise Exception("No fallback embedding model available")
            except Exception as fallback_error:
                print(f"❌ Fallback embedding also failed: {fallback_error}")
                raise
        else:
            raise

def validate_embedding_dimensions(embeddings: List[List[float]], context: str = ""):
    """Validate that embeddings have the expected dimensions"""
    if not embeddings:
        return
    
    for i, embedding in enumerate(embeddings):
        if len(embedding) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"Embedding dimension mismatch {context}: "
                f"expected {EMBEDDING_DIMENSIONS}D, got {len(embedding)}D at index {i}. "
                f"Current method: {EMBEDDING_METHOD}"
            )

class CourseVectorDB:
    def __init__(self, course_id: str):
        self.course_id = course_id
        self.collection_name = f"course_{course_id}"
        self.collection = None
        
        # PERFORMANCE OPTIMIZATION: Preference processing cache
        self._preference_cache = {}  # Cache for preference scores by chunk_id
        self._preference_cache_valid = False  # Whether cache is up to date
        self._cached_user_preferences = None  # The preferences used for current cache
        
        # Initialize ChromaDB client with in-memory storage to avoid compaction errors
        try:
            print("🗄️ Initializing ChromaDB client (in-memory)...")
            chroma_client = chromadb.Client()  # In-memory client
            print("✅ ChromaDB client initialized successfully (in-memory)")
        except Exception as e:
            print(f"❌ Failed to initialize ChromaDB client: {e}")
            raise HTTPException(status_code=500, detail="Failed to initialize vector database")
        
        # Create collection for this course
        try:
            self.collection = chroma_client.create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"}
            )
            print(f"✅ Created vector collection: {self.collection_name}")
        except Exception as e:
            print(f"❌ Failed to create collection {self.collection_name}: {e}")
            raise HTTPException(status_code=500, detail="Failed to create vector database collection")
        
    async def store_chunks(self, chunks: List[str], metadata: List[Dict] | None = None):
        """Store document chunks with embeddings"""
        if not chunks:
            print("⚠️  No chunks to store")
            return
            
        # Validate input
        if len(chunks) > 10000:  # Security limit
            raise HTTPException(status_code=400, detail="Too many chunks (max 10,000)")
        
        # Filter out empty or very short chunks
        valid_chunks = []
        valid_metadata = []
        
        for i, chunk in enumerate(chunks):
            if isinstance(chunk, str) and len(chunk.strip()) > 10:  # Minimum length
                valid_chunks.append(chunk.strip())
                if metadata and i < len(metadata):
                    # Store only essential, simple metadata fields to avoid ChromaDB compaction errors
                    meta = metadata[i]
                    sanitized_meta = {
                        "chunk_id": int(meta.get("chunk_id", i)),
                        "course_id": str(meta.get("course_id", "unknown"))[:50],
                        "chunk_type": str(meta.get("chunk_type", "unknown"))[:30],
                        "char_count": int(meta.get("char_count", len(chunk)))
                    }
                    
                    # Handle source documents as simple string (essential for filtering)
                    source_docs = meta.get("source_documents", [])
                    if isinstance(source_docs, list) and source_docs:
                        # Store first source as primary, concatenate others
                        sanitized_meta["source"] = str(source_docs[0])[:100]
                        if len(source_docs) > 1:
                            sanitized_meta["source_documents"] = ", ".join(str(s) for s in source_docs[:3])[:200]
                        else:
                            sanitized_meta["source_documents"] = sanitized_meta["source"]
                    else:
                        sanitized_meta["source"] = "unknown"
                        sanitized_meta["source_documents"] = "unknown"
                    
                    # Handle document types as simple string
                    doc_types = meta.get("document_types", [])
                    if isinstance(doc_types, list) and doc_types:
                        sanitized_meta["document_types"] = ", ".join(str(t) for t in doc_types[:2])[:50]
                    else:
                        sanitized_meta["document_types"] = str(doc_types)[:50] if doc_types else "unknown"
                    
                    # Store page numbers as simple string (for citations)  
                    page_nums = meta.get("page_numbers", [])
                    if isinstance(page_nums, list) and page_nums:
                        page_str = ",".join(str(int(p)) for p in page_nums[:5] if isinstance(p, (int, float)))
                        sanitized_meta["page_numbers"] = page_str[:30] if page_str else ""
                    else:
                        sanitized_meta["page_numbers"] = ""
                    
                    # Handle semantic section information (NEW - replaces chapter info)
                    section_types = meta.get("section_types", [])
                    if isinstance(section_types, list) and section_types:
                        sanitized_meta["section_types"] = ",".join(str(t) for t in section_types[:5])[:100]
                    else:
                        sanitized_meta["section_types"] = ""
                    
                    # Store content categories (theoretical, practical, etc.)
                    content_categories = meta.get("content_categories", [])
                    if isinstance(content_categories, list) and content_categories:
                        sanitized_meta["content_categories"] = ",".join(str(c) for c in content_categories[:3])[:50]
                    else:
                        sanitized_meta["content_categories"] = ""
                    
                    # Store difficulty levels
                    difficulties = meta.get("difficulties", [])
                    if isinstance(difficulties, list) and difficulties:
                        sanitized_meta["difficulties"] = ",".join(str(d) for d in difficulties[:3])[:50]
                    else:
                        sanitized_meta["difficulties"] = ""
                    
                    # Store document type and domain from intelligence analysis
                    sanitized_meta["document_type"] = str(meta.get("document_type", "unknown"))[:30]
                    sanitized_meta["document_domain"] = str(meta.get("document_domain", "general"))[:30]
                    
                    # Store structural context from chunking process
                    structural_context = meta.get("structural_context", {})
                    if isinstance(structural_context, dict) and structural_context:
                        # Extract structural section IDs and headings from structural context
                        section_ids = []
                        headings = []
                        numberings = []
                        
                        for elem_type, elem_data in structural_context.items():
                            if isinstance(elem_data, dict):
                                elem_id = elem_data.get("element_id", f"{elem_type}_unknown")
                                elem_title = elem_data.get("title", "")
                                elem_numbering = elem_data.get("numbering", "")
                                
                                section_ids.append(elem_id)
                                if elem_title:
                                    headings.append(f"{elem_type}:{elem_title}")
                                if elem_numbering:
                                    numberings.append(f"{elem_type}:{elem_numbering}")
                        
                        sanitized_meta["structural_section_ids"] = ",".join(section_ids[:5])[:200]
                        sanitized_meta["structural_headings"] = ",".join(headings[:3])[:300]
                        sanitized_meta["structural_numberings"] = ",".join(numberings[:3])[:200]
                        
                        # Store structural types for filtering (chapter, section, etc.)
                        structural_types = list(structural_context.keys())[:3]
                        sanitized_meta["structural_types"] = ",".join(structural_types)[:100]
                        
                        print(f"   📍 Stored structural context: {structural_types}")
                    else:
                        # Fallback: try legacy structural fields
                        structural_ids = meta.get("structural_section_ids", [])
                        if isinstance(structural_ids, list) and structural_ids:
                            sanitized_meta["structural_section_ids"] = ",".join(str(s) for s in structural_ids[:5])[:200]
                        else:
                            sanitized_meta["structural_section_ids"] = ""
                        
                        structural_headings = meta.get("structural_headings", [])
                        if isinstance(structural_headings, list) and structural_headings:
                            sanitized_meta["structural_headings"] = ",".join(str(h) for h in structural_headings[:3])[:300]
                        else:
                            sanitized_meta["structural_headings"] = ""
                        
                        sanitized_meta["structural_numberings"] = ""
                        sanitized_meta["structural_types"] = ""
                    
                    # Legacy section numberings (now handled above in structural_numberings)
                    if "structural_numberings" not in sanitized_meta or not sanitized_meta["structural_numberings"]:
                        section_numberings = meta.get("section_numberings", [])
                        if isinstance(section_numberings, list) and section_numberings:
                            sanitized_meta["section_numberings"] = ",".join(str(n) for n in section_numberings[:5])[:100]
                        else:
                            sanitized_meta["section_numberings"] = ""
                    else:
                        # Use structural numberings as section numberings for backward compatibility
                        sanitized_meta["section_numberings"] = sanitized_meta["structural_numberings"]
                    
                    valid_metadata.append(sanitized_meta)
                else:
                    valid_metadata.append({
                        "chunk_id": i,
                        "course_id": "unknown",  
                        "chunk_type": "unknown",
                        "char_count": len(chunk),
                        "source": "unknown",
                        "source_documents": "unknown",
                        "document_types": "unknown",
                        "page_numbers": "",
                        "section_types": "",  # Semantic section types
                        "content_categories": "",  # Content categories
                        "difficulties": "",  # Difficulty levels
                        "document_type": "unknown",  # Document type from intelligence
                        "document_domain": "general",  # Document domain
                        "structural_section_ids": "",  # Structural section IDs
                        "structural_headings": "",  # Structural headings  
                        "structural_numberings": "",  # Structural numberings
                        "structural_types": "",  # Structural element types
                        "section_numberings": ""  # Legacy section numberings
                    })
        
        if not valid_chunks:
            print("⚠️  No valid chunks to store")
            return
            
        print(f"🔄 Generating embeddings for {len(valid_chunks)} chunks...")
        
        try:
            # Generate embeddings using Mistral or local model
            embeddings = await generate_embeddings(valid_chunks)
            
            # Store in vector DB with unique IDs
            ids = [f"chunk_{uuid.uuid4().hex[:8]}_{i}" for i in range(len(valid_chunks))]
            
            # Try to add to collection with error recovery
            try:
                # Ensure embeddings are in the right format for ChromaDB
                processed_embeddings = []
                for embedding in embeddings:
                    if hasattr(embedding, 'tolist'):
                        processed_embeddings.append(embedding.tolist())
                    else:
                        processed_embeddings.append(embedding)
                
                self.collection.add(
                    documents=valid_chunks,
                    embeddings=processed_embeddings,
                    ids=ids,
                    metadatas=valid_metadata
                )
                print(f"✅ Stored {len(valid_chunks)} chunks in vector database")
            except Exception as add_error:
                print(f"[warn] ChromaDB error: {add_error}")
                print("[info] Retrying with minimal metadata...")
                
                # Fallback: Store with minimal metadata
                minimal_metadata = [{"chunk_id": i} for i in range(len(valid_chunks))]
                
                self.collection.add(
                    documents=valid_chunks,
                    embeddings=processed_embeddings,  # Use same processed embeddings
                    ids=ids,
                    metadatas=minimal_metadata
                )
                print(f"✅ Stored {len(valid_chunks)} chunks with minimal metadata")
            
        except Exception as e:
            print(f"❌ Failed to store chunks: {e}")
            raise HTTPException(status_code=500, detail="Failed to store content in vector database")
    
    async def warm_preference_cache(self, user_preferences: List[UserPreference], structural_map: Optional[Dict] = None) -> None:
        """
        PERFORMANCE OPTIMIZATION: Process ALL preferences ONCE and cache results
        This prevents redundant preference processing for each batch during course generation
        """
        if not user_preferences:
            self._preference_cache_valid = False
            return
            
        print(f"🔥 Warming preference cache for {len(user_preferences)} preferences...")
        start_time = time.time()
        
        try:
            # Get ALL chunks from the database for preference processing
            all_results = self.collection.query(
                query_embeddings=[[0.0] * EMBEDDING_DIMENSIONS],  # Dummy query to get all
                n_results=self.collection.count(),  # Get all chunks
                include=["metadatas", "documents"]  # Only include what we need for cache warming
            )
            
            if not all_results or not all_results.get('documents'):
                print("⚠️  No chunks found for preference cache warming")
                return
                
            # Convert to format expected by preference processing
            chunks = []
            chunk_ids = all_results.get('ids', [[]])[0]  # ChromaDB returns nested lists, get first batch
            documents = all_results.get('documents', [[]])[0]  # Get first batch
            metadatas = all_results.get('metadatas', [[]])[0]  # Get first batch
            
            print(f"🔍 Debug: Found {len(chunk_ids)} chunks, first chunk_id type: {type(chunk_ids[0]) if chunk_ids else 'None'}")
            
            for i, (chunk_id, doc, meta) in enumerate(zip(chunk_ids, documents, metadatas)):
                # Ensure chunk_id is a string for dictionary key
                if isinstance(chunk_id, list):
                    chunk_id_str = str(chunk_id[0]) if chunk_id else f"chunk_{i}"
                else:
                    chunk_id_str = str(chunk_id) if chunk_id else f"chunk_{i}"
                
                chunk = {
                    "chunk_text": doc,
                    "metadata": meta or {},
                    "similarity_score": 1.0,  # Not relevant for cache warming
                    "chunk_id": chunk_id_str  # Use string version
                }
                chunks.append(chunk)
            
            # Process ALL chunks with preferences in ONE batch operation
            from services.preference_integration import apply_preferences_to_chunks
            
            print(f"📊 Processing {len(chunks)} chunks with {len(user_preferences)} preferences...")
            processed_chunks = await apply_preferences_to_chunks(
                chunks, user_preferences, structural_map
            )
            
            # Cache the preference scores by chunk_id
            self._preference_cache = {}
            for chunk in processed_chunks:
                chunk_id = chunk.get('chunk_id')
                if chunk_id:
                    self._preference_cache[chunk_id] = {
                        'preference_score': chunk.get('preference_score', 0.0),
                        'combined_score': chunk.get('combined_score', chunk.get('similarity_score', 0.0)),
                        'preference_matches': chunk.get('preference_matches', []),
                        'preference_explanations': chunk.get('preference_explanations', [])
                    }
            
            # Mark cache as valid and store the preferences used
            self._preference_cache_valid = True
            self._cached_user_preferences = user_preferences.copy()
            
            elapsed = time.time() - start_time
            print(f"✅ Preference cache warmed: {len(self._preference_cache)} chunks processed in {elapsed:.2f}s")
            
        except Exception as e:
            print(f"❌ Failed to warm preference cache: {e}")
            self._preference_cache_valid = False
            import traceback
            traceback.print_exc()
    
    def clear_preference_cache(self) -> None:
        """Clear the preference cache (useful when preferences change)"""
        self._preference_cache = {}
        self._preference_cache_valid = False
        self._cached_user_preferences = None
        print("🧹 Preference cache cleared")
    
    async def query_relevant_chunks(self, query: str, top_k: int = 5) -> List[str]:
        """Find most relevant chunks for a query"""
        if not query or not query.strip():
            return []
            
        # Sanitize and validate query
        query = query.strip()[:1000]  # Limit query length for security
        top_k = min(max(1, top_k), 50)  # Limit between 1 and 50
        
        try:
            # Generate query embedding using Mistral or local model
            query_embeddings = await generate_embeddings([query])
            results = self.collection.query(
                query_embeddings=query_embeddings,
                n_results=top_k,
                include=["metadatas", "documents", "distances"]  # Specify what we need
            )
            
            documents = results['documents'][0] if results['documents'] else []
            print(f"🔍 Found {len(documents)} relevant chunks for query: '{query[:50]}...'")
            return documents
            
        except Exception as e:
            print(f"❌ Failed to query chunks: {e}")
            return []
    
    async def query_with_rewritten_queries(
        self, 
        base_query: str, 
        user_instructions: str,
        top_k: int = 15, 
        source_filters: Optional[List[str]] = None,
        available_sources: Optional[List[str]] = None,
        available_doc_types: Optional[List[str]] = None,
        source_metadata: Optional[List[Dict]] = None,
        structural_map: Optional[Dict] = None,
        parsed_preferences: Optional[List] = None  # NEW: Accept pre-parsed preferences
    ) -> List[Dict[str, Any]]:
        """
        Query using the Query Rewriting approach - most generalizable constraint system.
        
        Args:
            base_query: The main query/topic the user is asking about
            user_instructions: Raw user instructions with constraints
            top_k: Number of final results to return
            source_filters: Optional source filters for backwards compatibility
            available_sources: List of available source filenames
            available_doc_types: List of available document types  
            source_metadata: Optional metadata about sources
            structural_map: Optional structural map for document type classification
            parsed_preferences: Optional pre-parsed preferences to avoid redundant parsing
            
        Returns:
            Merged and deduplicated results from all sub-queries
        """
        # Initialize start_time at function start to avoid scoping issues
        start_time = time.time()
        
        try:
            if not user_instructions or not user_instructions.strip():
                # No constraints - fall back to regular search
                return await self.query_source_aware_chunks(base_query, top_k, source_filters, structural_map=structural_map)
                
            # Use pre-parsed preferences if available, otherwise parse them
            if parsed_preferences is not None:
                user_preferences = parsed_preferences
                print(f"🔄 Using pre-parsed preferences: {len(user_preferences)} preferences")
                query_logger.info(f"Using Pre-parsed Preferences", extra={
                    "preferences_count": len(user_preferences),
                    "base_query": base_query,
                    "preferences": [{"type": p.preference_type, "action": p.action.value, "targets": p.target_values[:3]} for p in user_preferences[:5]]
                })
            else:
                # Import here to avoid circular dependencies
                from services.llm_service import parse_user_instructions_to_preferences
                
                # Parse user instructions into UserPreference objects
                parsing_start = time.time()
                print(f"🔄 Parsing user instructions into preferences...")
                query_logger.info(f"Generalized Preference Parsing Started", extra={
                    "user_instructions": user_instructions[:200] + "..." if len(user_instructions) > 200 else user_instructions,
                    "base_query": base_query,
                    "available_sources_count": len(available_sources or []),
                    "available_doc_types": available_doc_types or []
                })
                
                from utils.logging_utils import get_llm_logger
                llm_logger = get_llm_logger()
                user_preferences = await parse_user_instructions_to_preferences(
                    user_instructions=user_instructions,
                    base_query=base_query,
                    available_sources=available_sources or [],
                    available_doc_types=available_doc_types or [],
                    source_metadata=source_metadata,
                    llm_logger=llm_logger
                )
                
                query_parsing_time = time.time() - parsing_start
                print(f"📝 Generated {len(user_preferences)} user preferences")
                query_logger.info(f"Preference Parsing Completed", extra={
                    "preferences_generated": len(user_preferences),
                    "parsing_duration_ms": int(query_parsing_time * 1000),
                    "preferences": [{"type": p.preference_type, "action": p.action.value, "targets": p.target_values[:3]} for p in user_preferences[:5]]
                })
            
            # Execute query with preference-based filtering
            query_execution_start = time.time()
            print(f"🔍 Executing preference-based query...")
            
            # Extract source filters from preferences
            source_preferences = [p for p in user_preferences if p.preference_type == "source"]
            extracted_source_filters = []
            for pref in source_preferences:
                if pref.action in [PreferenceAction.INCLUDE, PreferenceAction.PRIORITIZE]:
                    extracted_source_filters.extend(pref.target_values)
            
            # Use extracted source filters, fallback to provided ones
            final_source_filters = extracted_source_filters if extracted_source_filters else source_filters
            
            # Execute the query with all preferences applied
            query_start = time.time()
            all_results = await self.query_source_aware_chunks(
                query=base_query,
                top_k=top_k * 3,  # Get more results for preference filtering
                source_filters=final_source_filters,
                user_preferences=user_preferences,  # Pass preferences directly
                structural_map=structural_map  # Pass structural map for document type classification
            )
            
            query_duration = time.time() - query_start
            total_execution_time = time.time() - query_execution_start
            print(f"📊 Collected {len(all_results)} results with preference filtering")
            
            query_logger.info(f"Preference-based Query Executed", extra={
                "results_found": len(all_results),
                "execution_duration_ms": int(query_duration * 1000),
                "source_filters_applied": final_source_filters,
                "preferences_count": len(user_preferences),
                "top_similarity_scores": [r.get("similarity_score", 0) for r in all_results[:3]]
            })
            
            # Intelligent deduplication and merging
            dedup_start = time.time()
            final_results = self._deduplicate_and_merge_results(all_results, top_k)
            dedup_time = time.time() - dedup_start
            
            print(f"✅ After deduplication: {len(final_results)} unique results")
            
            # Log final summary
            total_time = time.time() - start_time
            query_logger.info(f"Preference-based Query Session Completed", extra={
                "total_duration_ms": int(total_time * 1000),
                "query_execution_duration_ms": int(total_execution_time * 1000),
                "deduplication_duration_ms": int(dedup_time * 1000),
                "total_results_collected": len(all_results),
                "final_unique_results": len(final_results),
                "deduplication_ratio": round((1 - len(final_results) / max(1, len(all_results))) * 100, 1),
                "preferences_applied": len(user_preferences)
            })
            
            return final_results
            
        except Exception as e:
            print(f"❌ Query rewriting failed: {e}")
            # Fallback to regular search
            return await self.query_source_aware_chunks(base_query, top_k, source_filters, structural_map=structural_map)

    async def get_section_chunks(
        self, 
        section: Dict[str, Any], 
        user_preferences: List = None,
        sanitized_instructions: str = "",
        available_sources: List[str] = None,
        available_doc_types: List[str] = None,
        source_metadata: List[Dict] = None,
        structural_maps: List[Dict] = None
    ) -> List[Dict[str, Any]]:
        """
        Aggregate and deduplicate chunks for an entire section.
        This replaces individual subsection chunk retrieval for section-level batch generation.
        """
        section_title = section.get('title', 'Unknown Section')
        subsections = section.get('subsections', [])
        
        print(f"🔍 Aggregating chunks for section: '{section_title}' ({len(subsections)} subsections)")
        
        all_chunks = []
        seen_chunk_ids = set()
        section_queries = []
        
        # Collect all queries and key terms from subsections
        for i, subsection in enumerate(subsections):
            subsection_title = subsection.get('title', f'Subsection {i+1}')
            key_terms = subsection.get('key_terms_for_retrieval', [])
            key_terms_str = ' '.join(key_terms) if key_terms else ''
            
            # Create enhanced query for this subsection
            enhanced_query = f"{subsection_title} {key_terms_str}".strip()
            section_queries.append({
                'query': enhanced_query,
                'subsection_id': f"{section.get('section_number', 'X')}.{i+1}",
                'subsection_title': subsection_title,
                'content_type': subsection.get('suggested_content_type', 'Explanatory Text')
            })
        
        # Aggregate chunks from all subsection queries
        for query_info in section_queries:
            try:
                # Get chunks for this subsection's query
                if sanitized_instructions and sanitized_instructions.strip():
                    # Use preference-based query with pre-parsed preferences
                    primary_structural_map = structural_maps[0] if structural_maps else None
                    chunks = await self.query_with_rewritten_queries(
                        base_query=query_info['query'],
                        user_instructions=sanitized_instructions,
                        top_k=10,  # Get more chunks per subsection for section-level context
                        available_sources=available_sources,
                        available_doc_types=available_doc_types,
                        source_metadata=source_metadata,
                        structural_map=primary_structural_map,
                        parsed_preferences=user_preferences  # Pass pre-parsed preferences
                    )
                else:
                    # Fallback to traditional search
                    primary_structural_map = structural_maps[0] if structural_maps else None
                    chunks = await self.query_source_aware_chunks(
                        query_info['query'], 
                        top_k=10,
                        source_filters=None,
                        user_preferences=user_preferences,
                        structural_map=primary_structural_map
                    )
                
                # Add subsection context to chunks and deduplicate
                for chunk in chunks:
                    chunk_id = chunk.get('chunk_id', chunk.get('id', f"unknown_{len(all_chunks)}"))
                    
                    # Deduplicate by chunk_id
                    if chunk_id not in seen_chunk_ids:
                        # Add section-level metadata
                        chunk['section_relevance'] = {
                            'section_title': section_title,
                            'relevant_subsection': query_info['subsection_title'],
                            'subsection_id': query_info['subsection_id'],
                            'content_type': query_info['content_type'],
                            'query_used': query_info['query']
                        }
                        
                        all_chunks.append(chunk)
                        seen_chunk_ids.add(chunk_id)
                
                print(f"   📊 Query '{query_info['query'][:50]}...' returned {len(chunks)} chunks")
                
            except Exception as e:
                print(f"   ⚠️ Failed to get chunks for subsection '{query_info['subsection_title']}': {e}")
                continue
        
        # Sort chunks by relevance score and limit total
        all_chunks.sort(key=lambda x: x.get('similarity_score', 0), reverse=True)
        final_chunks = all_chunks[:30]  # Limit to top 30 chunks for context management
        
        print(f"📊 Section chunk aggregation complete: {len(final_chunks)} unique chunks from {len(subsections)} subsections")
        
        # Log source distribution for debugging
        source_distribution = {}
        for chunk in final_chunks:
            source = chunk.get('source', 'Unknown')
            source_distribution[source] = source_distribution.get(source, 0) + 1
        
        print(f"📊 Source distribution: {source_distribution}")
        
        return final_chunks

    def _deduplicate_and_merge_results(self, results: List[Dict], top_k: int) -> List[Dict]:
        """
        Intelligently deduplicate and merge results from multiple sub-queries.
        
        Args:
            results: All results from sub-queries 
            top_k: Number of final results to return
            
        Returns:
            Deduplicated and ranked results
        """
        if not results:
            return []
            
        # Group results by content similarity (simple approach: by chunk content hash)
        content_groups = {}
        for result in results:
            content_key = hash(result["content"][:500])  # Use first 500 chars as key
            
            if content_key not in content_groups:
                content_groups[content_key] = []
            content_groups[content_key].append(result)
        
        # For each group, select the best result and apply multi-query bonuses
        final_results = []
        for group in content_groups.values():
            # Sort by similarity score to get the best from this group
            group.sort(key=lambda x: x["similarity_score"], reverse=True)
            best_result = group[0].copy()
            
            # Apply multi-query bonus if multiple queries found this chunk
            if len(group) > 1:
                bonus_factor = 1.0 + (0.1 * (len(group) - 1))  # 10% bonus per additional query
                best_result["similarity_score"] *= bonus_factor
                
                # Merge constraint information from all queries that found this
                constraint_descriptions = []
                constraint_types = set()
                for res in group:
                    if "sub_query_info" in res:
                        desc = res["sub_query_info"].get("constraint_description", "")
                        if desc and desc not in constraint_descriptions:
                            constraint_descriptions.append(desc)
                        constraint_types.add(res["sub_query_info"].get("constraint_type", "general"))
                
                best_result["multi_query_bonus"] = {
                    "found_by_queries": len(group),
                    "bonus_factor": bonus_factor,
                    "matching_constraints": constraint_descriptions,
                    "constraint_types": list(constraint_types)
                }
            
            final_results.append(best_result)
        
        # Sort by final similarity score and return top k
        final_results.sort(key=lambda x: x["similarity_score"], reverse=True)
        return final_results[:top_k]

    async def _detect_chunk_content_types_on_demand(self, chunk_text: str, llm_logger=None) -> List[str]:
        """
        On-demand content type detection for chunks during search.
        This is more efficient than detecting during chunking.
        """
        try:
            from utils.chunking import detect_content_types
            return await detect_content_types(chunk_text, use_llm_fallback=True, llm_logger=llm_logger)
        except Exception as e:
            print(f"[warn] On-demand content type detection failed: {e}")
            # Fallback to regex-only detection
            from utils.chunking import _detect_obvious_content_types
            return _detect_obvious_content_types(chunk_text) or ["general"]

    async def query_source_aware_chunks(self, query: str, top_k: int = 5, source_filters: Optional[List[str]] = None, user_instructions: Optional[str] = None, user_preferences: Optional[List[UserPreference]] = None, structural_section_filter: Optional[List[str]] = None, structural_map: Optional[Dict] = None) -> List[Dict]:
        """Query with semantic search + generalized preference filtering and ranking
        
        Args:
            query: The search query
            top_k: Number of results to return
            source_filters: Optional list of source filenames to filter by
            user_instructions: Raw user instructions (for backward compatibility - will be converted to preferences)
            user_preferences: List of UserPreference objects for advanced filtering and ranking
            structural_section_filter: Optional list of structural section IDs to filter by (e.g., ["chapter_1", "section_3_2"])
            structural_map: Optional structural map to use as fallback when chunk metadata lacks document type
        """
        try:
            if not self.collection:
                print("❌ No collection available for querying")
                return []
            
            # Query the collection with expanded results for source diversity
            # Smart Constraint Mode: Get more results to ensure multi-source representation
            expanded_results = max(top_k * 4, 30)  # Minimum 30, scale with top_k for larger requests
            
            # Generate query embedding using our unified embedding function (Mistral or local)
            query_embeddings = await generate_embeddings([query])
            validate_embedding_dimensions(query_embeddings, "in query_source_aware_chunks")
            
            result = self.collection.query(
                query_embeddings=query_embeddings,
                n_results=min(expanded_results, 100),  # Increased max limit for better source coverage
                include=["metadatas", "documents", "distances"]  # ChromaDB 1.0.15 doesn't support "ids"
            )
            
            if not result or not result.get("documents") or not result["documents"]:
                print(f"⚠️ No results found for query: '{query[:50]}...'")
                return []
            
            # Process and enrich results
            documents = result["documents"][0]
            metadatas = result["metadatas"][0]
            distances = result["distances"][0]
            # Generate synthetic IDs since ChromaDB 1.0.15 doesn't return them
            ids = [f"chunk_{i}" for i in range(len(documents))]
            
            processed_results = []
            for i, (doc, meta, chunk_id) in enumerate(zip(documents, metadatas, ids)):
                if not doc or not doc.strip():
                    continue
                
                # Apply mandatory source filtering if requested (Smart Constraint Mode)
                if source_filters:
                    chunk_sources_str = meta.get("source_documents", "")
                    primary_source = meta.get("source", "")
                    # MANDATORY: Chunk MUST be from one of the specified sources
                    if not any(source in chunk_sources_str or source in primary_source for source in source_filters):
                        continue  # REJECT chunk completely - not from requested sources
                
                # Apply Universal Structural Filter Engine (Smart Constraint Mode)
                if structural_section_filter:
                    chunk_structural_ids_str = meta.get("structural_section_ids", "")
                    if chunk_structural_ids_str:
                        # Parse the chunk's structural section IDs
                        chunk_structural_ids = [s.strip() for s in chunk_structural_ids_str.split(",") if s.strip()]
                        
                        # Apply universal structural filtering with inclusion/exclusion logic
                        if not self._evaluate_universal_structural_constraints(chunk_structural_ids, structural_section_filter):
                            continue  # REJECT chunk - doesn't meet structural constraints
                    else:
                        # If chunk has no structural IDs but filtering is requested, reject it
                        continue
                
                # Handle source documents (now stored as simple strings)
                source_documents_str = meta.get("source_documents", "unknown")
                if source_documents_str and source_documents_str != "unknown":
                    # Split comma-separated sources back into list
                    source_documents = [s.strip() for s in source_documents_str.split(",") if s.strip()]
                else:
                    source_documents = [meta.get("source", "unknown")]
                
                # Handle document types (now stored as simple strings)
                document_types_str = meta.get("document_types", "unknown") 
                if document_types_str and document_types_str != "unknown":
                    # Split comma-separated types back into list
                    document_types = [t.strip() for t in document_types_str.split(",") if t.strip()]
                else:
                    document_types = ["unknown"]
                
                # Handle page numbers (now stored as simple comma-separated string)
                page_numbers = []
                page_numbers_str = meta.get("page_numbers", "")
                if page_numbers_str:
                    try:
                        page_numbers = [int(p.strip()) for p in page_numbers_str.split(",") if p.strip().isdigit()]
                    except Exception as e:
                        print(f"[warn] Error parsing page_numbers: {e}")
                        page_numbers = []
                
                # Handle semantic section information (NEW - replaces chapter info)
                section_types = []
                section_types_str = meta.get("section_types", "")
                if section_types_str:
                    try:
                        section_types = [t.strip() for t in section_types_str.split(",") if t.strip()]
                    except Exception as e:
                        print(f"[warn] Error parsing section_types: {e}")
                        section_types = []
                
                # Handle content categories
                content_categories = []
                content_categories_str = meta.get("content_categories", "")
                if content_categories_str:
                    try:
                        content_categories = [c.strip() for c in content_categories_str.split(",") if c.strip()]
                    except Exception as e:
                        print(f"[warn] Error parsing content_categories: {e}")
                        content_categories = []
                
                # Handle difficulty levels
                difficulties = []
                difficulties_str = meta.get("difficulties", "")
                if difficulties_str:
                    try:
                        difficulties = [d.strip() for d in difficulties_str.split(",") if d.strip()]
                    except Exception as e:
                        print(f"[warn] Error parsing difficulties: {e}")
                        difficulties = []
                
                # Handle structural section identifiers (NEW - for precise filtering)
                structural_section_ids = []
                structural_ids_str = meta.get("structural_section_ids", "")
                if structural_ids_str:
                    try:
                        structural_section_ids = [s.strip() for s in structural_ids_str.split(",") if s.strip()]
                    except Exception as e:
                        print(f"[warn] Error parsing structural_section_ids: {e}")
                        structural_section_ids = []
                
                # Handle structural headings
                structural_headings = []
                structural_headings_str = meta.get("structural_headings", "")
                if structural_headings_str:
                    try:
                        structural_headings = [h.strip() for h in structural_headings_str.split(",") if h.strip()]
                    except Exception as e:
                        print(f"[warn] Error parsing structural_headings: {e}")
                        structural_headings = []
                
                # Handle section numberings
                section_numberings = []
                section_numberings_str = meta.get("section_numberings", "")
                if section_numberings_str:
                    try:
                        section_numberings = [n.strip() for n in section_numberings_str.split(",") if n.strip()]
                    except Exception as e:
                        print(f"[warn] Error parsing section_numberings: {e}")
                        section_numberings = []
                
                # Extract document intelligence metadata
                document_type_intel = meta.get("document_type", "unknown")
                document_domain = meta.get("document_domain", "general")
                
                # Content segments - no longer stored in metadata due to ChromaDB limitations
                # This will be empty but maintained for compatibility
                content_segments = []
                
                # Build enriched metadata with reconstructed lists
                enriched_meta = meta.copy()
                enriched_meta["source_documents"] = source_documents
                enriched_meta["document_types"] = document_types
                enriched_meta["content_segments"] = content_segments
                enriched_meta["page_numbers"] = page_numbers
                enriched_meta["section_types"] = section_types  # Semantic section types
                enriched_meta["content_categories"] = content_categories  # Content categories
                enriched_meta["difficulties"] = difficulties  # Difficulty levels
                enriched_meta["structural_section_ids"] = structural_section_ids  # NEW: Structural section IDs for filtering
                enriched_meta["structural_headings"] = structural_headings  # NEW: Structural headings
                enriched_meta["section_numberings"] = section_numberings  # NEW: Section numberings
                enriched_meta["document_type_intel"] = document_type_intel  # Intelligence-based doc type
                enriched_meta["document_domain"] = document_domain  # Document domain
                
                processed_results.append({
                    "content": doc,
                    "metadata": enriched_meta,
                    "similarity_score": 1 - (distances[i] if i < len(distances) else 0),
                    "id": chunk_id,  # Add ChromaDB ID for cache lookup
                    "source_documents": source_documents if source_documents else ["unknown"],
                    "document_types": document_types if document_types else ["unknown"],
                    "page_numbers": page_numbers,
                    "content_segments": content_segments,  # Include for downstream use
                    "section_types": section_types,  # Semantic section types
                    "content_categories": content_categories,  # Content categories  
                    "difficulties": difficulties,  # Difficulty levels
                    "structural_section_ids": structural_section_ids,  # NEW: Structural section IDs for filtering
                    "structural_headings": structural_headings,  # NEW: Structural headings
                    "section_numberings": section_numberings,  # NEW: Section numberings
                    "document_type_intel": document_type_intel,  # Intelligence-based doc type
                    "document_domain": document_domain  # Document domain
                })
            
            # Using LLM-optimized queries instead of expensive content filtering
            
            # Apply similarity threshold filter to remove poor matches
            SIMILARITY_THRESHOLD = 0.6  # Cosine similarity threshold (adjustable)
            if processed_results:
                original_count = len(processed_results)
                processed_results = [
                    result for result in processed_results 
                    if result.get("similarity_score", 0) >= SIMILARITY_THRESHOLD
                ]
                filtered_count = len(processed_results)
                if filtered_count < original_count:
                    print(f"🔍 Similarity filter: {original_count} → {filtered_count} chunks (threshold: {SIMILARITY_THRESHOLD})")
            
            # Apply user preference-based ranking if provided (use generalized preferences)
            if user_preferences and processed_results:
                processed_results = await self._apply_generalized_preference_ranking(processed_results, user_preferences, structural_map)
            elif user_instructions and processed_results:
                # Fallback: if only raw instructions provided, do legacy analysis (for backward compatibility)
                print(f"[warn] Using legacy user instruction analysis - consider using pre-analyzed preferences for better performance")
                processed_results = await self._apply_user_instruction_ranking_legacy(processed_results, user_instructions)
            
            # Apply Smart Constraint Mode source diversification
            if processed_results:
                final_results = self._ensure_source_diversity_smart_constraint(processed_results, top_k, user_preferences)
            else:
                final_results = []
            
            filter_desc = ""
            if source_filters:
                filter_desc += f" (source filter: {source_filters})"
            if structural_section_filter:
                filter_desc += f" (structural filter: {structural_section_filter})"
            
            print(f"🔍 Found {len(final_results)} filtered chunks for query: '{query[:50]}...'{filter_desc}")
            
            return final_results
            
        except Exception as e:
            print(f"❌ Failed to query source-aware chunks: {e}")
            return []

    def _extract_relevant_content_segments(self, results: List[Dict], query: str) -> List[Dict]:
        """
        Extract the most relevant segments from potentially mixed-topic chunks.
        Instead of discarding contaminated chunks, intelligently extract the relevant parts.
        """
        if not results or not query:
            return results
        
        query_terms = set(query.lower().split())
        enhanced_results = []
        
        for result in results:
            content = result.get("content", "")
            if not content:
                enhanced_results.append(result)
                continue
            
            # Split content into sentences for relevance analysis
            sentences = self._split_into_sentences(content)
            
            if len(sentences) <= 2:
                # Short content - keep as is
                enhanced_results.append(result)
                continue
            
            # Score each sentence for relevance to the query
            sentence_scores = []
            for sentence in sentences:
                score = self._calculate_sentence_relevance(sentence, query_terms)
                sentence_scores.append((sentence, score))
            
            # Sort by relevance score
            sentence_scores.sort(key=lambda x: x[1], reverse=True)
            
            # Keep top relevant sentences (at least 2, up to 75% of original)
            keep_count = max(2, min(len(sentences), int(len(sentences) * 0.75)))
            relevant_sentences = [sent for sent, _ in sentence_scores[:keep_count]]
            
            # Reconstruct content maintaining natural order
            filtered_content = self._reconstruct_natural_order(sentences, relevant_sentences)
            
            # Create enhanced result with relevance metadata
            enhanced_result = result.copy()
            enhanced_result["content"] = filtered_content
            enhanced_result["original_length"] = len(content)
            enhanced_result["filtered_length"] = len(filtered_content)
            enhanced_result["relevance_ratio"] = len(filtered_content) / max(len(content), 1)
            
            # Boost similarity score for highly relevant extractions
            if enhanced_result["relevance_ratio"] > 0.8:
                enhanced_result["similarity_score"] *= 1.1  # 10% boost for highly relevant content
            
            enhanced_results.append(enhanced_result)
        
        # Log extraction summary
        original_total = sum(len(r.get("content", "")) for r in results)
        filtered_total = sum(len(r.get("content", "")) for r in enhanced_results)
        compression_ratio = filtered_total / max(original_total, 1)
        
        print(f"   📝 Content extraction: {original_total:,} → {filtered_total:,} chars ({compression_ratio:.1%} retained)")
        
        return enhanced_results

    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences using simple rules."""
        import re
        
        # Split on sentence endings, but preserve structure
        sentences = re.split(r'(?<=[.!?])\s+', text)
        
        # Clean and filter
        cleaned_sentences = []
        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) > 10:  # Minimum sentence length
                cleaned_sentences.append(sentence)
        
        return cleaned_sentences

    def _calculate_sentence_relevance(self, sentence: str, query_terms: set) -> float:
        """Calculate how relevant a sentence is to the query terms."""
        sentence_lower = sentence.lower()
        sentence_words = set(sentence_lower.split())
        
        # Direct term matches (highest weight)
        direct_matches = len(query_terms & sentence_words)
        direct_score = direct_matches / max(len(query_terms), 1)
        
        # Partial matches (medium weight)
        partial_matches = 0
        for query_term in query_terms:
            if any(query_term in word or word in query_term for word in sentence_words if len(word) > 3):
                partial_matches += 1
        partial_score = partial_matches / max(len(query_terms), 1)
        
        # Technical term density (low weight)
        tech_terms = len([word for word in sentence_words if len(word) > 6])
        tech_score = min(tech_terms / max(len(sentence_words), 1), 0.5)
        
        # Combined relevance score
        relevance = (direct_score * 0.6) + (partial_score * 0.3) + (tech_score * 0.1)
        
        return relevance

    def _reconstruct_natural_order(self, original_sentences: List[str], relevant_sentences: List[str]) -> str:
        """Reconstruct content maintaining the natural order of relevant sentences."""
        # Create a mapping of sentences to their original positions
        sentence_positions = {sent: i for i, sent in enumerate(original_sentences)}
        
        # Sort relevant sentences by their original position
        ordered_relevant = sorted(relevant_sentences, key=lambda s: sentence_positions.get(s, 0))
        
        # Join with appropriate spacing
        return ' '.join(ordered_relevant)

    async def _apply_generalized_preference_ranking(self, results: List[Dict], user_preferences: List[UserPreference], structural_map: Optional[Dict] = None) -> List[Dict]:
        """Apply generalized user preferences using CACHE OPTIMIZED approach
        
        Args:
            results: List of chunk results to rank
            user_preferences: List of UserPreference objects for advanced filtering and ranking
            structural_map: Optional structural map to use for document type classification
        """
        try:
            if not user_preferences:
                return results
            
            # CHECK CACHE: If cache is valid and preferences match, use cached scores
            if (self._preference_cache_valid and 
                self._cached_user_preferences and 
                len(user_preferences) == len(self._cached_user_preferences)):
                
                # Quick check if preferences are the same (simplified comparison)
                cache_valid = True
                for new_pref, cached_pref in zip(user_preferences, self._cached_user_preferences):
                    if (new_pref.preference_type != cached_pref.preference_type or
                        new_pref.target_values != cached_pref.target_values or
                        new_pref.match_strategy != cached_pref.match_strategy):
                        cache_valid = False
                        break
                
                if cache_valid:
                    print(f"⚡ Using CACHED preference scores for {len(results)} results (MASSIVE SPEEDUP)")
                    
                    # Apply cached preference scores to results
                    ranked_results = []
                    for result in results:
                        chunk_id = result.get("id") or result.get("chunk_id") 
                        
                        if chunk_id and chunk_id in self._preference_cache:
                            # Use cached preference data
                            cached_data = self._preference_cache[chunk_id]
                            original_similarity = result.get("similarity_score", 0)
                            preference_score = cached_data.get('preference_score', 0)
                            
                            # Hybrid scoring: 70% semantic similarity + 30% preference score
                            hybrid_score = (0.7 * original_similarity) + (0.3 * preference_score)
                            
                            result_copy = result.copy()
                            result_copy.update({
                                "similarity_score": hybrid_score,
                                "original_similarity": original_similarity,
                                "preference_score": preference_score,
                                "preference_matches": cached_data.get('preference_matches', []),
                                "preference_explanations": cached_data.get('preference_explanations', [])
                            })
                            ranked_results.append(result_copy)
                        else:
                            # No cached data for this chunk, use original result
                            ranked_results.append(result)
                    
                    # Sort by hybrid score (descending)
                    ranked_results.sort(key=lambda x: x.get("similarity_score", 0), reverse=True)
                    return ranked_results
            
            # FALLBACK: If cache is invalid or preferences changed, do full processing
            print(f"📊 Cache miss - processing {len(user_preferences)} preferences (consider warming cache)")
            from services.preference_integration import apply_preferences_to_chunks
            
            # Convert results to the format expected by preference_integration
            chunks = []
            for result in results:
                chunk = {
                    "chunk_text": result.get("content", ""),
                    "metadata": result.get("metadata", {}),
                    "similarity_score": result.get("similarity_score", 0),
                    **result  # Include all other fields
                }
                chunks.append(chunk)
            
            # Apply preferences using the batch optimized approach
            enhanced_chunks = await apply_preferences_to_chunks(chunks, user_preferences, structural_map)
            
            # Convert back to results format
            ranked_results = []
            for chunk in enhanced_chunks:
                # Combine preference score with original similarity score
                original_similarity = chunk.get("similarity_score", 0)
                preference_score = chunk.get("preference_score", 0)
                
                # Hybrid scoring: 70% semantic similarity + 30% preference score
                hybrid_score = (0.7 * original_similarity) + (0.3 * preference_score)
                
                result = {
                    "content": chunk.get("chunk_text", chunk.get("content", "")),
                    "metadata": chunk.get("metadata", {}),
                    "similarity_score": hybrid_score,
                    "original_similarity": original_similarity,
                    "preference_score": preference_score,
                    **{k: v for k, v in chunk.items() if k not in ["chunk_text", "metadata", "similarity_score"]}
                }
                ranked_results.append(result)
            
            # Sort by hybrid score
            ranked_results.sort(key=lambda x: x["similarity_score"], reverse=True)
            
            print(f"✅ Batch preference ranking complete")
            return ranked_results
            
        except Exception as e:
            print(f"[error] Failed to apply generalized preference ranking: {e}")
            import traceback
            traceback.print_exc()
            return results
    
    def _ensure_source_diversity_smart_constraint(self, results: List[Dict], top_k: int, user_preferences: Optional[List[UserPreference]] = None) -> List[Dict]:
        """Smart Constraint Mode: Ensure optimal multi-source representation within user constraints.
        
        Args:
            results: List of chunk results (already filtered by mandatory constraints)
            top_k: Number of results to return
            user_preferences: User preferences for prioritized sources
            
        Returns:
            Optimally selected results ensuring source diversity and content quality
        """
        if not results:
            return results
            
        if len(results) <= top_k:
            return results
            
        # Group results by primary source
        source_groups = {}
        for result in results:
            sources = result.get("source_documents", ["unknown"])
            primary_source = sources[0] if sources else "unknown"
            
            if primary_source not in source_groups:
                source_groups[primary_source] = []
            source_groups[primary_source].append(result)
        
        # Single source case - return top results
        if len(source_groups) == 1:
            return results[:top_k]
            
        # Multi-source optimization - extract prioritized sources from preferences
        prioritized_sources = []
        if user_preferences:
            for pref in user_preferences:
                if (pref.preference_type == "source" and 
                    pref.action in [PreferenceAction.PRIORITIZE, PreferenceAction.INCLUDE]):
                    prioritized_sources.extend(pref.target_values)
        
        # Calculate optimal distribution
        available_sources = list(source_groups.keys())
        min_per_source = max(1, top_k // len(available_sources))  # Ensure each source gets representation
        remaining_slots = top_k - (min_per_source * len(available_sources))
        
        # Allocate slots based on source priority and content quality
        source_allocations = {}
        for source in available_sources:
            # Base allocation
            source_allocations[source] = min_per_source
            
            # Bonus allocation for prioritized sources
            if source in prioritized_sources and remaining_slots > 0:
                bonus = min(remaining_slots, len(source_groups[source]) - min_per_source)
                source_allocations[source] += bonus
                remaining_slots -= bonus
        
        # Distribute any remaining slots based on content quality
        while remaining_slots > 0:
            best_source = None
            best_score = -1
            
            for source, chunks in source_groups.items():
                if source_allocations[source] < len(chunks):
                    # Get the next chunk's similarity score
                    next_chunk_score = chunks[source_allocations[source]].get("similarity_score", 0)
                    if next_chunk_score > best_score:
                        best_score = next_chunk_score
                        best_source = source
            
            if best_source:
                source_allocations[best_source] += 1
                remaining_slots -= 1
            else:
                break  # No more chunks available
        
        # Select chunks according to allocations
        selected_results = []
        for source, allocation in source_allocations.items():
            chunks = source_groups[source][:allocation]  # Take top N chunks from this source
            selected_results.extend(chunks)
        
        # Sort final results by similarity score to maintain quality
        selected_results.sort(key=lambda x: x.get("similarity_score", 0), reverse=True)
        
        print(f"    📊 Smart constraint selection: {len(selected_results)} chunks from {len(source_groups)} sources")
        for source, allocation in source_allocations.items():
            if allocation > 0:
                print(f"    📄 {source[:50]}{'...' if len(source) > 50 else ''}: {allocation} chunks")
        
        return selected_results[:top_k]
    
    def _evaluate_universal_structural_constraints(self, chunk_structural_ids: List[str], constraint_filters: List[str]) -> bool:
        """Truly Universal Structural Filter: Works with ANY hierarchical structure.
        
        Pure structural pattern matching for any document type or naming convention:
        - Textbooks: chapter_7_section_1 
        - APIs: endpoint_users_method_POST_param_auth
        - Medical: patient_2024_03_visit_primary_diagnosis_A
        - Business: report_Q1_section_findings_item_3
        - Software: module_auth_class_User_method_login
        - Legal: title_5_chapter_B_section_12_clause_a
        - Research: experiment_5_group_control_day_14_measurement_blood
        - Financial: statement_2024_assets_current_cash_account_checking
        - ANYTHING: prefix_level1_level2_level3_levelN...
        
        Args:
            chunk_structural_ids: List of structural IDs for this chunk
            constraint_filters: List of user-requested structural constraints
            
        Returns:
            True if chunk meets constraints, False if it should be rejected
        """
        if not constraint_filters:
            return True  # No constraints = accept all
            
        if not chunk_structural_ids:
            return False  # Chunk has no structure but constraints exist = reject
        
        # Parse constraints into inclusion and exclusion sets
        inclusions = []
        exclusions = []
        
        for constraint in constraint_filters:
            constraint = constraint.strip()
            if constraint.startswith("NOT ") or constraint.startswith("!"):
                # Exclusion constraint: "NOT chapter_12" or "!section_13_1"
                exclusion_id = constraint.replace("NOT ", "").replace("!", "").strip()
                if exclusion_id:
                    exclusions.append(exclusion_id)
            else:
                # Inclusion constraint: any hierarchical structure
                inclusions.append(constraint)
        
        # Step 1: Check exclusions first (any match = immediate rejection)
        for exclusion_id in exclusions:
            for chunk_id in chunk_structural_ids:
                if self._universal_structural_match(chunk_id, exclusion_id):
                    return False  # REJECT: chunk matches excluded structure
        
        # Step 2: Check inclusions (at least one must match)
        if not inclusions:
            return True  # No inclusions specified, only exclusions were checked
        
        for inclusion_id in inclusions:
            for chunk_id in chunk_structural_ids:
                if self._universal_structural_match(chunk_id, inclusion_id):
                    return True  # ACCEPT: chunk matches included structure
        
        return False  # REJECT: chunk doesn't match any inclusion constraints
    
    def _universal_structural_match(self, chunk_id: str, constraint_id: str) -> bool:
        """Pure hierarchical matching logic - works with ANY naming convention.
        
        Examples that work identically:
        - chunk: "chapter_7_section_1", constraint: "chapter_7" → True (parent-child)
        - chunk: "api_users_POST", constraint: "api_users_POST_auth" → True (child-parent) 
        - chunk: "patient_2024_visit_3", constraint: "patient_2024" → True (parent-child)
        - chunk: "experiment_5_group_A", constraint: "experiment_6" → False (different hierarchy)
        - chunk: "report_Q1_findings", constraint: "report_Q1_findings" → True (exact)
        
        Hierarchical Logic:
        - Exact match: Always true
        - Parent-child: constraint is prefix of chunk hierarchy
        - Child-parent: chunk is prefix of constraint hierarchy  
        - Sibling: Different branches = false
        """
        # Exact match
        if chunk_id == constraint_id:
            return True
        
        # Parse both IDs into hierarchical components
        chunk_hierarchy = self._parse_universal_hierarchy(chunk_id)
        constraint_hierarchy = self._parse_universal_hierarchy(constraint_id)
        
        if not chunk_hierarchy or not constraint_hierarchy:
            return False
        
        # Universal hierarchical matching
        chunk_len = len(chunk_hierarchy)
        constraint_len = len(constraint_hierarchy)
        
        if constraint_len < chunk_len:
            # Parent-child: constraint is broader (e.g., "chapter_7" matches "chapter_7_section_1")
            return chunk_hierarchy[:constraint_len] == constraint_hierarchy
        elif constraint_len > chunk_len:
            # Child-parent: constraint is more specific (e.g., "chapter_7_section_1" matches "chapter_7")
            return constraint_hierarchy[:chunk_len] == chunk_hierarchy
        else:
            # Same level: must match exactly
            return chunk_hierarchy == constraint_hierarchy
    
    def _parse_universal_hierarchy(self, structural_id: str) -> List[str]:
        """Parse ANY structural ID into hierarchical components.
        
        Pure splitting on underscores - no document type assumptions:
        - "chapter_7_section_1" → ["chapter", "7", "section", "1"]
        - "api_users_POST_auth" → ["api", "users", "POST", "auth"]  
        - "patient_2024_visit_3_diagnosis_primary" → ["patient", "2024", "visit", "3", "diagnosis", "primary"]
        - "anything_level1_level2" → ["anything", "level1", "level2"]
        - "single" → ["single"]
        - "" → []
        
        Works with any naming convention, any depth, any identifiers.
        """
        if not structural_id:
            return []
        
        # Simple split on underscores - universal for any naming scheme
        components = [part.strip() for part in structural_id.split("_") if part.strip()]
        return components
            
    async def _apply_user_instruction_ranking_legacy(self, results: List[Dict], instructions: str) -> List[Dict]:
        """Apply intelligent LLM-based understanding of user source preferences (LEGACY - less efficient)
        
        This method is kept for backward compatibility but should be avoided in favor of pre-analyzed preferences.
        """
        try:
            # Collect unique sources and document types from results
            all_sources = set()
            all_doc_types = set()
            source_metadata = []
            
            for result in results:
                sources = result.get("source_documents", [])
                doc_types = result.get("document_types", [])
                all_sources.update(sources)
                all_doc_types.update(doc_types)
                
                # Build metadata for the preference analyzer
                for source in sources:
                    if source not in [m.get("filename") for m in source_metadata]:
                        source_metadata.append({
                            "filename": source,
                            "preview": result["content"][:500] if result.get("content") else "",
                            "char_count": len(result.get("content", "")),
                            "document_type": doc_types[0] if doc_types else "unknown"
                        })
            
            # Use generalized preference system
            from services.preference_integration import parse_user_preferences
            
            # Create a sample document context from results
            sample_text = " ".join([r.get("content", "")[:500] for r in results[:5]])
            
            generalized_prefs = parse_user_preferences(sample_text, instructions)
            return await self._apply_generalized_preference_ranking(results, generalized_prefs, None)
            
        except Exception as e:
            print(f"[error] Failed to apply LLM-based user instruction ranking: {e}")
            import traceback
            traceback.print_exc()
            return results
    
    
    async def batch_generate_query_embeddings(self, queries: List[str]) -> Dict[str, List[float]]:
        """Generate embeddings for multiple queries in batch to optimize performance
        
        Args:
            queries: List of query strings to generate embeddings for
            
        Returns:
            Dictionary mapping query -> embedding vector
        """
        if not queries:
            return {}
            
        try:
            print(f"🚀 BATCH EMBEDDING: Generating embeddings for {len(queries)} queries in one batch call")
            start_time = time.time()
            
            # Generate all embeddings in one batch call
            embeddings = await generate_embeddings(queries)
            
            # Create query -> embedding mapping
            query_embedding_map = {}
            for i, query in enumerate(queries):
                if i < len(embeddings):
                    query_embedding_map[query] = embeddings[i]
                else:
                    print(f"⚠️  Missing embedding for query {i}: {query[:50]}...")
                    
            elapsed = time.time() - start_time
            print(f"✅ BATCH EMBEDDING COMPLETE: {len(queries)} queries processed in {elapsed:.2f}s ({elapsed/len(queries):.3f}s per query)")
            
            return query_embedding_map
            
        except Exception as e:
            print(f"❌ Batch embedding generation failed: {e}")
            return {}
    
    async def query_multiple_with_cached_embeddings(
        self, 
        query_embedding_map: Dict[str, List[float]], 
        top_k: int = 5,
        source_filters: Optional[List[str]] = None,
        user_preferences: Optional[List[UserPreference]] = None,
        structural_map: Optional[Dict] = None
    ) -> Dict[str, List[Dict]]:
        """Query multiple cached embeddings efficiently
        
        Args:
            query_embedding_map: Pre-computed query -> embedding mapping
            top_k: Number of results per query
            source_filters: Optional source filters
            user_preferences: Optional user preferences
            structural_map: Optional structural map
            
        Returns:
            Dictionary mapping query -> results
        """
        if not query_embedding_map:
            return {}
            
        try:
            print(f"🔍 BATCH QUERY: Processing {len(query_embedding_map)} cached embeddings")
            start_time = time.time()
            
            results = {}
            for query, embedding in query_embedding_map.items():
                try:
                    # Use cached embedding to avoid regenerating
                    result = self.collection.query(
                        query_embeddings=[embedding],
                        n_results=min(top_k * 4, 50),  # Get more for filtering
                        include=["metadatas", "documents", "distances"]
                    )
                    
                    # Process results similar to query_source_aware_chunks
                    processed_results = await self._process_query_results(
                        result, top_k, source_filters, user_preferences, structural_map
                    )
                    
                    results[query] = processed_results
                    
                except Exception as e:
                    print(f"⚠️  Failed to query for '{query[:50]}...': {e}")
                    results[query] = []
            
            elapsed = time.time() - start_time
            print(f"✅ BATCH QUERY COMPLETE: {len(query_embedding_map)} queries processed in {elapsed:.2f}s")
            
            return results
            
        except Exception as e:
            print(f"❌ Batch query failed: {e}")
            return {}

    async def _process_query_results(
        self, 
        result: Dict, 
        top_k: int,
        source_filters: Optional[List[str]] = None,
        user_preferences: Optional[List[UserPreference]] = None,
        structural_map: Optional[Dict] = None
    ) -> List[Dict]:
        """Process ChromaDB query results into standardized format
        
        This extracts the common result processing logic from query_source_aware_chunks
        """
        if not result or not result.get("documents") or not result["documents"]:
            return []
        
        # Process and enrich results (extracted from query_source_aware_chunks)
        documents = result["documents"][0]
        metadatas = result["metadatas"][0]
        distances = result["distances"][0]
        # Generate synthetic IDs since ChromaDB 1.0.15 doesn't return them
        ids = [f"chunk_{i}" for i in range(len(documents))]
        
        processed_results = []
        for i, (doc, meta, chunk_id) in enumerate(zip(documents, metadatas, ids)):
            if not doc or not doc.strip():
                continue
            
            # Apply mandatory source filtering if requested
            if source_filters:
                chunk_sources_str = meta.get("source_documents", "")
                primary_source = meta.get("source", "")
                if not any(source in chunk_sources_str or source in primary_source for source in source_filters):
                    continue  # REJECT chunk completely - not from requested sources
            
            # Reconstruct metadata (same logic as query_source_aware_chunks)
            source_documents_str = meta.get("source_documents", "unknown")
            if source_documents_str and source_documents_str != "unknown":
                source_documents = [s.strip() for s in source_documents_str.split(",") if s.strip()]
            else:
                source_documents = [meta.get("source", "unknown")]
            
            document_types_str = meta.get("document_types", "unknown") 
            if document_types_str and document_types_str != "unknown":
                document_types = [t.strip() for t in document_types_str.split(",") if t.strip()]
            else:
                document_types = ["unknown"]
            
            # Handle page numbers
            page_numbers = []
            page_numbers_str = meta.get("page_numbers", "")
            if page_numbers_str:
                try:
                    page_numbers = [int(p.strip()) for p in page_numbers_str.split(",") if p.strip().isdigit()]
                except Exception:
                    page_numbers = []
            
            # Build enriched metadata
            enriched_meta = meta.copy()
            enriched_meta["source_documents"] = source_documents
            enriched_meta["document_types"] = document_types
            enriched_meta["page_numbers"] = page_numbers
            
            processed_results.append({
                "content": doc,
                "metadata": enriched_meta,
                "similarity_score": 1 - (distances[i] if i < len(distances) else 0),
                "id": chunk_id,
                "source_documents": source_documents,
                "document_types": document_types,
                "page_numbers": page_numbers,
            })
        
        # Apply similarity threshold filter
        SIMILARITY_THRESHOLD = 0.6
        if processed_results:
            original_count = len(processed_results)
            processed_results = [
                result for result in processed_results 
                if result.get("similarity_score", 0) >= SIMILARITY_THRESHOLD
            ]
            filtered_count = len(processed_results)
            if filtered_count < original_count:
                print(f"🔍 Similarity filter: {original_count} → {filtered_count} chunks (threshold: {SIMILARITY_THRESHOLD})")
        
        # Apply user preference ranking if provided
        if user_preferences and processed_results:
            processed_results = await self._apply_generalized_preference_ranking(processed_results, user_preferences, structural_map)
        
        # Apply source diversity
        if processed_results:
            final_results = self._ensure_source_diversity_smart_constraint(processed_results, top_k, user_preferences)
        else:
            final_results = []
        
        return final_results

    def cleanup(self):
        """Clean up vector database resources"""
        try:
            if hasattr(self, 'collection') and self.collection is not None:
                # For in-memory ChromaDB, we don't need to explicitly delete collections
                # They are automatically cleaned up when the client is destroyed
                print(f"🧹 Cleaned up vector collection: {self.collection_name}")
                self.collection = None
            else:
                print(f"🧹 No collection to cleanup for: {self.collection_name}")
        except Exception as e:
            # In-memory databases may not support explicit cleanup - this is expected
            print(f"ℹ️  Cleanup info for {self.collection_name}: {e}")  # Changed from warning to info

def get_embedding_model():
    """Get the global embedding model instance"""
    return embedding_model

def get_chroma_client():
    """Get the global ChromaDB client instance"""
    return chroma_client