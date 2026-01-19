"""
Integration layer for generalized preferences with existing agentic pipeline.
Provides backward compatibility while enabling new flexible preference system.
"""

from typing import Dict, List, Any, Optional
from services.generalized_preferences import (
    GeneralizedDocumentAnalyzer, 
    PreferenceMatcher,
    UserPreference,
    MatchStrategy,
    PreferenceAction,
    parse_natural_language_preferences
)
from services.batch_preference_processor import batch_processor
import logging

class PreferenceIntegrationService:
    """Service to integrate generalized preferences with existing pipeline"""
    
    def __init__(self):
        self.analyzer = GeneralizedDocumentAnalyzer()
        self.matcher = PreferenceMatcher()
    
    def migrate_legacy_preferences(self, legacy_prefs: Dict[str, Any]) -> List[UserPreference]:
        """
        Convert legacy preference format to generalized UserPreference objects
        Maintains backward compatibility with existing preference structure
        """
        preferences = []
        
        # Convert prioritize_sources
        prioritize_sources = legacy_prefs.get("prioritize_sources", [])
        if prioritize_sources:
            preferences.append(UserPreference(
                preference_type="source",
                match_strategy=MatchStrategy.EXACT,
                target_values=prioritize_sources,
                action=PreferenceAction.PRIORITIZE,
                weight=legacy_prefs.get("boost_factor", 0.15)
            ))
        
        # Convert deprioritize_sources
        deprioritize_sources = legacy_prefs.get("deprioritize_sources", [])
        if deprioritize_sources:
            preferences.append(UserPreference(
                preference_type="source",
                match_strategy=MatchStrategy.EXACT,
                target_values=deprioritize_sources,
                action=PreferenceAction.DEPRIORITIZE,
                weight=legacy_prefs.get("boost_factor", 0.15)
            ))
        
        # Convert prioritize_types
        prioritize_types = legacy_prefs.get("prioritize_types", [])
        if prioritize_types:
            preferences.append(UserPreference(
                preference_type="document_type",
                match_strategy=MatchStrategy.EXACT,
                target_values=prioritize_types,
                action=PreferenceAction.PRIORITIZE,
                weight=legacy_prefs.get("boost_factor", 0.15)
            ))
        
        # Convert deprioritize_types
        deprioritize_types = legacy_prefs.get("deprioritize_types", [])
        if deprioritize_types:
            preferences.append(UserPreference(
                preference_type="document_type",
                match_strategy=MatchStrategy.EXACT,
                target_values=deprioritize_types,
                action=PreferenceAction.DEPRIORITIZE,
                weight=legacy_prefs.get("boost_factor", 0.15)
            ))
        
        # Convert section_requirements (enhanced granularity)
        section_reqs = legacy_prefs.get("section_requirements", {})
        specific_sections = section_reqs.get("specific_sections", [])
        if specific_sections:
            # Enhanced section detection - handles subsections like "6.1"
            preferences.append(UserPreference(
                preference_type="section",
                match_strategy=MatchStrategy.SEMANTIC,  # Better for subsection matching
                target_values=specific_sections,
                action=PreferenceAction.INCLUDE,
                weight=0.9,  # High weight for specific section requests
                context={
                    "section_type": section_reqs.get("section_type", "any"),
                    "scope": section_reqs.get("scope", "comprehensive"),
                    "hierarchical_matching": True  # Enable subsection detection
                }
            ))
        
        logging.info(f"Migrated {len(preferences)} legacy preferences to generalized format")
        return preferences
    
    async def enhance_with_natural_language(self, text: str, natural_language_prefs: str, llm_logger=None, structural_elements=None, structural_map=None) -> List[UserPreference]:
        """
        Parse natural language preferences and convert to UserPreference objects
        Handles complex user requests like "Focus on mathematical content from sections 6.1 and 6.2"
        """
        try:
            # Get document profile for context-aware parsing
            profile = await self.analyzer.analyze_document(text, structural_map=structural_map)
            
            # Enhance profile with structural elements if available
            if structural_elements:
                # Add extracted structural elements to the profile
                enhanced_structural_elements = []
                for elem in structural_elements:
                    if hasattr(elem, 'type') and hasattr(elem, 'title'):
                        enhanced_structural_elements.append({
                            'type': elem.type,
                            'title': elem.title,
                            'numbering': getattr(elem, 'numbering', ''),
                            'level': getattr(elem, 'level', 0),
                            'start_pos': getattr(elem, 'start_pos', 0),
                            'end_pos': getattr(elem, 'end_pos', 0)
                        })
                    elif isinstance(elem, dict):
                        enhanced_structural_elements.append(elem)
                
                # Override the analyzer's structural elements with the extracted ones
                profile.structural_elements = enhanced_structural_elements
                print(f"   📋 Enhanced profile with {len(enhanced_structural_elements)} structural elements")
            
            # Parse natural language with LLM using enhanced profile
            preferences = await parse_natural_language_preferences(natural_language_prefs, profile, llm_logger)
            
            logging.info(f"Parsed {len(preferences)} preferences from natural language: '{natural_language_prefs}'")
            
            return preferences
            
        except Exception as e:
            logging.error(f"Failed to parse natural language preferences: {e}")
            return []
    
    async def apply_preferences_to_chunks(self, chunks: List[Dict[str, Any]], 
                                  preferences: List[UserPreference], 
                                  structural_map: Dict = None) -> List[Dict[str, Any]]:
        """
        Apply generalized preferences to filter and rank chunks - BATCH OPTIMIZED
        Processes multiple chunks in a single LLM call for massive performance improvement
        """
        if not preferences:
            return chunks
        
        # Limit chunks to process (we're typically working with top-k anyway)
        MAX_CHUNKS = 20
        raw_chunks = chunks[:MAX_CHUNKS]
        
        # STANDARDIZATION: Validate and normalize chunk format
        chunks_to_process = []
        for i, chunk in enumerate(raw_chunks):
            if chunk is None:
                continue
                
            # Ensure chunk is a dict with required structure
            if isinstance(chunk, str):
                # Convert string chunks to proper format
                logging.warning(f"⚠️  Chunk {i} is string, converting to dict format")
                normalized_chunk = {
                    "chunk_text": chunk,
                    "metadata": {},
                    "similarity_score": 1.0,
                    "chunk_id": f"chunk_{i}"
                }
                chunks_to_process.append(normalized_chunk)
            elif isinstance(chunk, dict):
                # Ensure required keys exist
                normalized_chunk = {
                    "chunk_text": chunk.get("chunk_text", chunk.get("text", chunk.get("content", ""))),
                    "metadata": chunk.get("metadata", {}),
                    "similarity_score": chunk.get("similarity_score", 1.0),
                    "chunk_id": chunk.get("chunk_id", f"chunk_{i}"),
                    **{k: v for k, v in chunk.items() if k not in ["chunk_text", "metadata", "similarity_score", "chunk_id"]}
                }
                chunks_to_process.append(normalized_chunk)
            else:
                logging.error(f"❌ Invalid chunk type at index {i}: {type(chunk)}. Expected dict or string.")
                raise TypeError(f"Chunk at index {i} has invalid type {type(chunk)}. Expected dict with 'chunk_text' key.")
        
        logging.info(f"🚀 BATCH MODE: Processing {len(chunks_to_process)} normalized chunks")
        
        # Extract chunk texts for batch processing
        chunk_texts = []
        valid_indices = []
        
        for i, chunk in enumerate(chunks_to_process):
            chunk_text = chunk["chunk_text"]  # Can access directly now since we normalized
            if chunk_text:
                chunk_texts.append(chunk_text)
                valid_indices.append(i)
        
        if not chunk_texts:
            return chunks
        
        try:
            # CRITICAL OPTIMIZATION: Analyze ALL chunks in ONE LLM call
            chunk_profiles = await batch_processor.batch_analyze_chunks(
                chunk_texts, preferences, structural_map
            )
            
            # Debug logging to understand what's being returned
            if chunk_profiles:
                first_profile = chunk_profiles[0]
                logging.info(f"🔍 Debug: First profile type: {type(first_profile)}")
                if hasattr(first_profile, 'content_types'):
                    logging.info(f"🔍 Debug: DocumentProfile with content_types: {len(first_profile.content_types)} items")
                elif isinstance(first_profile, dict):
                    logging.info(f"🔍 Debug: Dict profile keys: {list(first_profile.keys())}")
                else:
                    logging.info(f"🔍 Debug: Unknown profile type: {first_profile}")
            else:
                logging.info(f"🔍 Debug: No chunk profiles returned")
            
            # Pre-compute embeddings for ALL preference matching in one batch
            all_texts_to_embed = set()
            
            # Collect all preference target values
            for pref in preferences:
                for target in pref.target_values:
                    all_texts_to_embed.add(target)
            
            # Collect key text from profiles (limit to prevent explosion)
            for profile in chunk_profiles[:10]:  # Only first 10 to prevent timeout
                # Handle both DocumentProfile objects and dict objects
                if hasattr(profile, 'content_types'):
                    # DocumentProfile object
                    content_types = profile.content_types
                elif isinstance(profile, dict):
                    # Dict object (fallback)
                    content_types = profile.get('content_types', [])
                elif isinstance(profile, str):
                    # String profile (error case) - skip
                    logging.warning(f"⚠️  Profile is string, skipping: {profile[:50]}...")
                    continue
                else:
                    logging.warning(f"⚠️  Unknown profile type: {type(profile)}")
                    content_types = []
                
                if isinstance(content_types, list):
                    for ct in content_types[:3]:
                        if isinstance(ct, dict) and 'type' in ct:
                            all_texts_to_embed.add(ct['type'])
                        elif isinstance(ct, str):
                            all_texts_to_embed.add(ct)
                
                # Handle topics similarly
                if hasattr(profile, 'topics'):
                    # DocumentProfile object
                    topics = profile.topics
                elif isinstance(profile, dict):
                    # Dict object (fallback)
                    topics = profile.get('topics', [])
                elif isinstance(profile, str):
                    # String profile (error case) - already logged above
                    topics = []
                else:
                    topics = []
                
                if isinstance(topics, list):
                    for topic in topics[:3]:
                        if isinstance(topic, dict) and 'topic' in topic:
                            all_texts_to_embed.add(topic['topic'])
                        elif isinstance(topic, str):
                            all_texts_to_embed.add(topic)
            
            # Generate ALL embeddings in ONE call
            if all_texts_to_embed:
                from services.vector_service import generate_embeddings
                texts_list = list(all_texts_to_embed)[:50]  # Hard limit
                logging.info(f"📦 Generating {len(texts_list)} embeddings in batch")
                embeddings = await generate_embeddings(texts_list)
                
                # Create embedding cache for matcher with consistent key format
                embedding_cache = {}
                for i, text in enumerate(texts_list):
                    if i < len(embeddings):
                        # Use same key format as lookup: strip whitespace and limit length
                        cache_key = f"text_{str(text).strip()[:50]}"
                        embedding_cache[cache_key] = embeddings[i]
                        logging.info(f"🔑 CACHING: '{text}' -> key: '{cache_key}'")
                
                logging.info(f"✅ Cache populated with {len(embedding_cache)} embeddings")
                
                # Inject cache into matcher (preserve existing cache, just add new entries)
                if not hasattr(self.matcher, '_embedding_cache'):
                    self.matcher._embedding_cache = {}
                
                # Add new cache entries (don't clear existing ones)
                cache_before = len(self.matcher._embedding_cache)
                self.matcher._embedding_cache.update(embedding_cache)
                cache_after = len(self.matcher._embedding_cache)
                logging.info(f"📊 Cache updated: {cache_before} -> {cache_after} entries")
            
            # Now process chunks with cached data
            enhanced_chunks = []
            
            for idx, (chunk_idx, profile) in enumerate(zip(valid_indices, chunk_profiles)):
                chunk = chunks_to_process[chunk_idx]
                
                # Extract chunk text for LLM element extraction
                chunk_text = chunk.get("chunk_text", "")
                
                # Apply preferences (will use cached embeddings and source text for novel preferences)
                match_results = await self.matcher.apply_preferences(profile, preferences, source_text=chunk_text)
                
                # Calculate overall relevance score
                overall_score = sum(match_results['scores'].values())
                
                # Enhance chunk with preference data
                enhanced_chunk = chunk.copy()
                enhanced_chunk.update({
                    "preference_score": overall_score,
                    "preference_matches": match_results['matches'],
                    "preference_explanations": match_results['explanations'],
                    "document_profile": profile
                })
                
                # Only include chunks that meet preference criteria
                if self._chunk_meets_criteria(enhanced_chunk, preferences):
                    enhanced_chunks.append(enhanced_chunk)
            
            # Add remaining chunks without processing
            for chunk in chunks[MAX_CHUNKS:]:
                enhanced_chunks.append(chunk)
            
            # Sort by preference score (highest first)
            enhanced_chunks.sort(key=lambda x: x.get("preference_score", 0), reverse=True)
            
            logging.info(f"✅ Batch processing complete: {len(enhanced_chunks)} chunks")
            
            return enhanced_chunks
            
        except Exception as e:
            logging.error(f"Batch processing failed: {e}")
            # Fallback: return chunks as-is
            return chunks
    
    def _chunk_meets_criteria(self, chunk: Dict[str, Any], preferences: List[UserPreference]) -> bool:
        """
        Determine if chunk meets the preference criteria for inclusion
        """
        preference_score = chunk.get("preference_score", 0)
        
        # Check for explicit exclusion preferences
        for preference in preferences:
            if preference.action == PreferenceAction.EXCLUDE:
                # If any exclusion preference matches, exclude the chunk
                matches = chunk.get("preference_matches", [])
                for match_result in matches:
                    if (match_result.get("preference", {}).get("preference_type") == preference.preference_type and
                        match_result.get("score", 0) > 0.5):
                        return False
        
        # Check for inclusion preferences
        include_prefs = [p for p in preferences if p.action == PreferenceAction.INCLUDE]
        if include_prefs:
            # Must match at least one inclusion preference
            for match_result in chunk.get("preference_matches", []):
                if match_result.get("score", 0) > 0.3:  # Threshold for inclusion
                    return True
            return False
        
        # If no explicit inclusion rules, include based on general score
        return preference_score >= 0.1  # Minimum relevance threshold
    
    def get_legacy_format_summary(self, preferences: List[UserPreference]) -> Dict[str, Any]:
        """
        Convert generalized preferences back to legacy format for backward compatibility
        Used for logging and existing systems that expect old format
        """
        summary = {
            "prioritize_sources": [],
            "deprioritize_sources": [],
            "prioritize_types": [],
            "deprioritize_types": [],
            "boost_factor": 0.15,
            "section_requirements": {
                "specific_sections": [],
                "section_type": "none",
                "scope": "comprehensive"
            },
            "general_preferences": {
                "unmatched_instructions": "",
                "suggested_approach": "standard"
            }
        }
        
        for pref in preferences:
            if pref.preference_type == "source":
                if pref.action == PreferenceAction.PRIORITIZE:
                    summary["prioritize_sources"].extend(pref.target_values)
                elif pref.action == PreferenceAction.DEPRIORITIZE:
                    summary["deprioritize_sources"].extend(pref.target_values)
            elif pref.preference_type == "document_type":
                if pref.action == PreferenceAction.PRIORITIZE:
                    summary["prioritize_types"].extend(pref.target_values)
                elif pref.action == PreferenceAction.DEPRIORITIZE:
                    summary["deprioritize_types"].extend(pref.target_values)
            elif pref.preference_type == "section":
                summary["section_requirements"]["specific_sections"].extend(pref.target_values)
                if pref.context:
                    summary["section_requirements"]["section_type"] = pref.context.get("section_type", "any")
                    summary["section_requirements"]["scope"] = pref.context.get("scope", "comprehensive")
            
            # Use highest weight as boost factor
            if pref.weight > summary["boost_factor"]:
                summary["boost_factor"] = pref.weight
        
        return summary

# Global service instance
preference_integration = PreferenceIntegrationService()

# Convenience functions for pipeline integration
def migrate_user_preferences(legacy_prefs: Dict[str, Any]) -> List[UserPreference]:
    """Convert legacy preferences to generalized format"""
    return preference_integration.migrate_legacy_preferences(legacy_prefs)

async def parse_user_preferences(text: str, natural_language: str, llm_logger=None, structural_elements=None, structural_map=None) -> List[UserPreference]:
    """Parse natural language preferences with document context and structural elements"""
    return await preference_integration.enhance_with_natural_language(text, natural_language, llm_logger, structural_elements, structural_map)

async def apply_preferences_to_chunks(chunks: List[Dict[str, Any]], 
                              preferences: List[UserPreference],
                              structural_map: Dict = None) -> List[Dict[str, Any]]:
    """Apply generalized preferences to chunk filtering and ranking"""
    return await preference_integration.apply_preferences_to_chunks(chunks, preferences, structural_map)

def get_backward_compatible_summary(preferences: List[UserPreference]) -> Dict[str, Any]:
    """Get legacy format summary for existing pipeline components"""
    return preference_integration.get_legacy_format_summary(preferences)