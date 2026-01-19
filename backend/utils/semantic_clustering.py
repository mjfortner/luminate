import numpy as np
from typing import List, Dict, Any, Tuple
from sklearn.cluster import DBSCAN
from sentence_transformers import SentenceTransformer


class SemanticChunkClusterer:
    """Cluster semantically similar text chunks across documents.

    Improvements over the original version
    --------------------------------------
    • **Memory‑efficient DBSCAN** – operate directly on the embedding vectors with
      `metric="cosine"`; no dense *N×N* distance matrix is built.
    • **`min_samples` naming** – aligns with DBSCAN’s own terminology.
    • **Embedding normalisation** – `normalize_embeddings=True` guarantees that
      cosine distance = (1 – similarity).
    • **Safer NLTK usage** – auto‑downloads the *punkt* tokenizer if missing.
    • **Removed dead imports / comments tidied**.
    """

    def __init__(self, embedding_model: SentenceTransformer):
        self.embedding_model = embedding_model

    # ---------------------------------------------------------------------
    # Core public API
    # ---------------------------------------------------------------------
    def cluster_chunks_across_documents(
        self,
        all_chunks: List[Dict[str, Any]],
        *,
        similarity_threshold: float = 0.85,  # Increased from 0.75 to reduce aggressive clustering
        min_samples: int = 3,  # Increased from 2 to require more evidence for clustering
    ) -> List[Dict[str, Any]]:
        """Cluster similar chunks and return consolidated knowledge units.

        Parameters
        ----------
        all_chunks
            List of dictionaries with at least a ``'content'`` key and optional
            ``'metadata'``.
        similarity_threshold
            Chunks with cosine *similarity* ≥ this value will be considered
            neighbours (``eps = 1 - similarity_threshold``).
        min_samples
            *DBSCAN* parameter – minimum samples required to form a dense
            region (core point).
        """
        if len(all_chunks) < 2:
            return all_chunks

        print(f"🔄 Clustering {len(all_chunks)} chunks across documents…")

        # -----------------------------------------------------------------
        # 1.  Embed & normalise
        # -----------------------------------------------------------------
        contents = [c["content"] for c in all_chunks]
        embeddings = self.embedding_model.encode(
            contents,
            show_progress_bar=True,
            convert_to_numpy=True,
            normalize_embeddings=True,  # ensures cosine distance in (0, 2)
        )

        # -----------------------------------------------------------------
        # 2.  Density‑based clustering on cosine distance
        # -----------------------------------------------------------------
        eps = 1 - similarity_threshold
        clustering = DBSCAN(
            eps=eps,
            min_samples=min_samples,
            metric="cosine",
            n_jobs=-1,
        ).fit(embeddings)

        clusters: Dict[int, List[Dict[str, Any]]] = {}
        noise_chunks: List[Dict[str, Any]] = []

        for idx, label in enumerate(clustering.labels_):
            (clusters if label != -1 else noise_chunks.append)(all_chunks[idx]) if label == -1 else clusters.setdefault(label, []).append(all_chunks[idx])

        print(f"✅ Found {len(clusters)} clusters with {len(noise_chunks)} singleton chunks")

        # Use source-tagged consolidation approach
        consolidated: List[Dict[str, Any]] = [
            self._merge_cluster(chunks, cid) for cid, chunks in clusters.items()
        ]

        # Preserve singletons with source metadata
        for chunk in noise_chunks:
            if 'metadata' not in chunk:
                chunk['metadata'] = {}
            chunk['metadata'].update({
                "cluster_info": {
                    "cluster_id": "singleton",
                    "cluster_size": 1,
                    "source_documents": [chunk.get("metadata", {}).get("source_filename", chunk.get("metadata", {}).get("filename", "unknown"))],
                    "document_types": [chunk.get("metadata", {}).get("document_type", "unknown")],
                },
                "content_segments": [{
                    "source_filename": chunk.get("metadata", {}).get("source_filename", chunk.get("metadata", {}).get("filename", "unknown")),
                    "document_type": chunk.get("metadata", {}).get("document_type", "unknown"),
                    "page_number": chunk.get("metadata", {}).get("page_number"),
                    "start_pos": 0,
                    "end_pos": len(chunk.get("content", "")),
                    "content_preview": chunk.get("content", "")[:100] + "..." if len(chunk.get("content", "")) > 100 else chunk.get("content", "")
                }]
            })
            consolidated.append(chunk)

        print(f"📦 Source-tagged consolidation: {len(all_chunks)} chunks → {len(consolidated)} tagged units")
        return consolidated


    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _merge_cluster(self, chunks: List[Dict[str, Any]], cid: int) -> Dict[str, Any]:
        """Merge all chunks in a cluster into one source-tagged consolidated record."""
        # Create source-tagged content with granular citation support
        tagged_content, content_segments = self._create_source_tagged_content(chunks)
        
        metas = [c.get("metadata", {}) for c in chunks]
        sources = {m.get("source_filename", m.get("filename", "unknown")) for m in metas}
        doc_types = {m.get("document_type", "unknown") for m in metas if m.get("document_type")}

        merged_metadata: Dict[str, Any] = {
            "cluster_info": {
                "cluster_id": cid,
                "cluster_size": len(chunks),
                "source_documents": sorted(sources),
                "document_types": sorted(doc_types) if doc_types else [],
                "source_chunks": len(chunks),
            },
            "content_stats": {
                "total_chars": len(tagged_content),
                "total_tokens": len(tagged_content.split()),
                "original_chunks": len(chunks),
            },
            "content_segments": content_segments,  # Granular source mapping
        }

        # Merge any additional metadata keys (de‑duplicate lists/sets)
        for meta in metas:
            for k, v in meta.items():
                if k == "filename" or k in merged_metadata:
                    continue
                if isinstance(v, (list, set)):
                    merged_metadata.setdefault(k, []).extend(list(v))
                elif v is not None:  # Skip None values
                    # Don't append complex objects like dicts to lists that will be deduplicated
                    if not isinstance(v, dict):
                        merged_metadata.setdefault(k, []).append(v)

        # De‑duplicate list values
        for k, v in merged_metadata.items():
            if isinstance(v, list):
                # Handle lists that might contain unhashable types (like dicts)
                try:
                    # Try to deduplicate if items are hashable
                    if all(isinstance(item, (str, int, float, bool, tuple, type(None))) for item in v):
                        merged_metadata[k] = sorted(set(v))
                    else:
                        # For unhashable items (like dicts), keep the list as-is
                        # but remove exact duplicates
                        unique_items = []
                        for item in v:
                            if item not in unique_items:
                                unique_items.append(item)
                        merged_metadata[k] = unique_items
                except (TypeError, ValueError):
                    # If any error occurs, keep the original list
                    pass

        return {
            "content": tagged_content,
            "metadata": merged_metadata,
            "chunk_type": "source_tagged_consolidated",
            "method": "semantic_clustering",
        }

    def _create_source_tagged_content(self, chunks: List[Dict[str, Any]]) -> tuple[str, List[Dict[str, Any]]]:
        """Create source-tagged content with granular citation tracking."""
        tagged_segments = []
        content_segments = []
        current_position = 0
        
        # Sort chunks by source priority or length (longest first for quality)
        sorted_chunks = sorted(chunks, key=lambda c: len(c.get("content", "")), reverse=True)
        
        for chunk in sorted_chunks:
            content = chunk.get("content", "").strip()
            if not content:
                continue
                
            metadata = chunk.get("metadata", {})
            source_filename = metadata.get("source_filename", metadata.get("filename", "unknown"))
            doc_type = metadata.get("document_type", "unknown")
            page_number = metadata.get("page_number")
            
            # Create source tag with metadata
            source_info = f"{source_filename}"
            if page_number:
                source_info += f":p{page_number}"
            if doc_type != "unknown":
                source_info += f"({doc_type})"
                
            # Tag the content
            tagged_content = f"[SOURCE:{source_info}]{content}[/SOURCE]"
            tagged_segments.append(tagged_content)
            
            # Track segment for granular citation
            segment_start = current_position
            segment_end = current_position + len(tagged_content)
            
            content_segments.append({
                "source_filename": source_filename,
                "document_type": doc_type,
                "page_number": page_number,
                "start_pos": segment_start,
                "end_pos": segment_end,
                "content_preview": content[:100] + "..." if len(content) > 100 else content
            })
            
            current_position = segment_end + 1  # +1 for separator space
        
        # Join segments with separator
        final_content = " ".join(tagged_segments)
        
        return final_content, content_segments

    # ------------------------------------------------------------------
    def _smart_content_merge(self, ordered_texts: List[str]) -> str:
        """Greedy redundancy‑aware merge (longest text first)."""
        if len(ordered_texts) == 1:
            return ordered_texts[0]

        base = ordered_texts[0]
        for add in ordered_texts[1:]:
            unique = self._extract_unique_sentences(base, add)
            if unique:
                base += "\n\n--- Additional Information ---\n" + unique
        return base.strip()

    # ------------------------------------------------------------------
    def _extract_unique_sentences(self, base: str, extra: str) -> str:
        """Return sentences in *extra* that are not ≈60 % word‑overlap with *base*."""
        import nltk

        try:
            nltk.data.find("tokenizers/punkt")
        except LookupError:
            nltk.download("punkt", quiet=True)

        base_sents = {s.lower() for s in nltk.sent_tokenize(base)}
        out: List[str] = []
        for sent in nltk.sent_tokenize(extra):
            s_l = sent.lower()
            if any(self._word_overlap(s_l, b) > 0.6 for b in base_sents):
                continue
            if len(sent.strip()) > 20:
                out.append(sent)
        return " ".join(out)

    @staticmethod
    def _word_overlap(a: str, b: str) -> float:
        wa, wb = set(a.split()), set(b.split())
        return len(wa & wb) / max(len(wa | wb), 1)


# ----------------------------------------------------------------------
# Convenience wrapper
# ----------------------------------------------------------------------

def cluster_chunks_from_multiple_documents(
    documents_chunks: List[Tuple[str, List[Dict[str, Any]]]],
    embedding_model: SentenceTransformer,
    *,
    similarity_threshold: float = 0.75,
    min_samples: int = 2,
) -> List[Dict[str, Any]]:
    """Flatten doc/chunk input and run clustering with default params."""
    all_chunks: List[Dict[str, Any]] = []
    for doc_name, chunks in documents_chunks:
        for ch in chunks:
            meta = ch.setdefault("metadata", {})
            meta["filename"] = doc_name
            all_chunks.append(ch)

    clusterer = SemanticChunkClusterer(embedding_model)
    return clusterer.cluster_chunks_across_documents(
        all_chunks,
        similarity_threshold=similarity_threshold,
        min_samples=min_samples,
    )


def strip_source_tags(content: str) -> str:
    """
    Strip source tags from content for user display.
    Handles nested brackets, multiple tags, and edge cases.
    
    Examples:
        '[SOURCE:file.pdf]Simple content[/SOURCE]' -> 'Simple content'
        '[SOURCE:f1.pdf]First[/SOURCE] [SOURCE:f2.pdf]Second[/SOURCE]' -> 'First Second'
        '[SOURCE:file.pdf]Content with [brackets] inside[/SOURCE]' -> 'Content with [brackets] inside'
    """
    if not content or not isinstance(content, str):
        return content or ""
    
    import re
    
    # Handle multiple source tags (non-greedy matching)
    # Pattern breakdown:
    # \[SOURCE:[^\]]+\] - Opening tag with any content except ]
    # (.*?) - Captured content (non-greedy)
    # \[/SOURCE\] - Closing tag
    cleaned = re.sub(r'\[SOURCE:[^\]]+\](.*?)\[/SOURCE\]', r'\1', content, flags=re.DOTALL)
    
    # Clean up any remaining malformed tags (opening or closing tags without pairs)
    cleaned = re.sub(r'\[/?SOURCE[^\]]*\]', '', cleaned)
    
    # Normalize whitespace (remove extra spaces from tag removal)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    
    return cleaned
