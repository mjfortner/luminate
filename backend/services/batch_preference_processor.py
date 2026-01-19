"""
Batch preference processor to eliminate redundant LLM calls
Processes multiple chunks in a single LLM call for efficiency
"""

from typing import List, Dict, Any
import json
import logging

class BatchPreferenceProcessor:
    """Process multiple chunks with preferences in a single LLM call"""
    
    async def batch_analyze_chunks(self, 
                                   chunk_texts: List[str], 
                                   preferences: List[Any],
                                   structural_map: Dict = None) -> List[Dict[str, Any]]:
        """
        Analyze multiple chunks in ONE LLM call instead of multiple calls per chunk
        """
        if not chunk_texts:
            return []
            
        # PERFORMANCE FIX: Limit batch size to prevent API timeouts
        MAX_BATCH_SIZE = 5  # Reduce from unlimited to 5 chunks per batch
        if len(chunk_texts) > MAX_BATCH_SIZE:
            logging.info(f"⚠️  Large batch detected: {len(chunk_texts)} chunks, processing in smaller batches of {MAX_BATCH_SIZE}")
            # Split into smaller batches and process recursively
            all_profiles = []
            for i in range(0, len(chunk_texts), MAX_BATCH_SIZE):
                batch_chunk_texts = chunk_texts[i:i + MAX_BATCH_SIZE]
                batch_profiles = await self.batch_analyze_chunks(batch_chunk_texts, preferences, structural_map)
                all_profiles.extend(batch_profiles)
            return all_profiles
        
        # Prepare batch prompt for manageable batch size
        batch_data = []
        for i, text in enumerate(chunk_texts):
            batch_data.append({
                "chunk_id": i,
                "text": text[:500]  # Truncate for efficiency
            })
        
        # Extract preference types we need to analyze
        preference_types = set()
        for i, pref in enumerate(preferences):
            # DEBUG: Log what type of object we received
            logging.info(f"🔍 DEBUG: Preference {i} type: {type(pref)}")
            
            # ROBUST: Handle both UserPreference objects and dictionaries
            if hasattr(pref, 'preference_type'):
                # UserPreference object - access attribute directly
                pref_type = pref.preference_type
                logging.info(f"🔍 DEBUG: Preference {i} has attribute preference_type: {pref_type}")
            elif isinstance(pref, dict):
                # Dictionary - use .get() method
                pref_type = pref.get('preference_type', 'unknown')
                logging.info(f"🔍 DEBUG: Preference {i} is dict with keys: {list(pref.keys())}")
            else:
                # Unknown type - log and skip
                logging.error(f"🔍 DEBUG: Preference {i} is unknown type: {pref}")
                continue
            
            preference_types.add(pref_type)
        
        # Single LLM call to analyze ALL chunks for ALL preference types
        prompt = f"""Analyze these {len(batch_data)} text chunks and extract relevant features for preference matching.

For each chunk, identify:
- Content type (mathematical, definition, example, visual, etc.)
- Topics covered
- Difficulty indicators
- Key concepts
- Learning approach suitability (understanding vs memorization)

Preference types to consider: {list(preference_types)}

Chunks to analyze:
{json.dumps(batch_data, indent=2)}

Return analysis for each chunk with extracted features."""
        
        try:
            from services.llm_service import call_llm_async_with_retry
            
            result = await call_llm_async_with_retry(
                model="gpt-4.1-mini",  # Use efficient model
                prompt=prompt,
                response_format="json_object",
                schema_type="batch_chunk_analysis",  # Use schema for structured output
                max_retries=1
            )
            
            # Parse results
            if isinstance(result, str):
                result = json.loads(result)
            
            # Extract chunk analyses from the structured response
            chunk_analyses = result.get("chunk_analyses", []) if isinstance(result, dict) else []
            
            # DEBUG: Log what we received
            logging.info(f"🔍 DEBUG: LLM returned {len(chunk_analyses)} chunk analyses")
            if chunk_analyses:
                logging.info(f"🔍 DEBUG: First analysis type: {type(chunk_analyses[0])}")
                if isinstance(chunk_analyses[0], dict):
                    logging.info(f"🔍 DEBUG: First analysis keys: {list(chunk_analyses[0].keys())}")
                else:
                    logging.info(f"🔍 DEBUG: First analysis content: {chunk_analyses[0]}")
            
            # Convert to document profiles
            profiles = []
            for i, analysis in enumerate(chunk_analyses):
                if not isinstance(analysis, dict):
                    logging.error(f"❌ Analysis {i} is not a dict: {type(analysis)} - {analysis}")
                    continue
                profile_dict = self._convert_to_profile(analysis, structural_map)
                # Convert dict to proper DocumentProfile object
                profile_obj = self._create_document_profile(profile_dict)
                profiles.append(profile_obj)
            
            # Pad with empty profiles if needed
            while len(profiles) < len(chunk_texts):
                empty_dict = self._empty_profile_dict(structural_map)
                empty_profile_obj = self._create_document_profile(empty_dict)
                profiles.append(empty_profile_obj)
            
            logging.info(f"✅ Batch analyzed {len(chunk_texts)} chunks in ONE LLM call")
            return profiles
            
        except Exception as e:
            logging.error(f"Batch analysis failed: {e}")
            # Return simple profiles as fallback
            fallback_profiles = []
            for _ in chunk_texts:
                empty_dict = self._empty_profile_dict(structural_map)
                empty_profile_obj = self._create_document_profile(empty_dict)
                fallback_profiles.append(empty_profile_obj)
            return fallback_profiles
    
    def _create_document_profile(self, profile_dict: Dict):
        """Helper method to create DocumentProfile objects consistently"""
        from services.generalized_preferences import DocumentProfile
        return DocumentProfile(
            structural_elements=profile_dict.get('structural_elements', []),
            content_types=profile_dict.get('content_types', []),
            topics=profile_dict.get('topics', []),
            difficulty_indicators=profile_dict.get('difficulty_indicators', []),
            learning_approaches=profile_dict.get('learning_approaches', []),
            metadata=profile_dict.get('metadata', {}),
            custom_attributes=profile_dict.get('custom_attributes', {})
        )
    
    def _convert_to_profile(self, analysis: Dict, structural_map: Dict = None) -> Dict:
        """Convert LLM analysis to document profile format"""
        metadata = {}
        if structural_map:
            metadata['type'] = structural_map.get('document_type', 'unknown')
            if 'document_metadata' in structural_map:
                metadata.update(structural_map['document_metadata'])
        
        # Extract semantic features for richer preference matching
        semantic_features = analysis.get('semantic_features', [])
        difficulty_indicators = []
        
        # Convert semantic features to difficulty indicators if present
        for feature in semantic_features:
            if feature.get('feature_type') == 'difficulty_level':
                difficulty_indicators.append({
                    'indicator': feature.get('feature', ''),
                    'confidence': feature.get('confidence', 0.5)
                })
        
        # VALIDATION: Ensure LLM returned correct data types
        content_types_raw = analysis.get('content_types', [])
        topics_raw = analysis.get('topics', [])
        
        # Fix potential string/list type issues
        if isinstance(content_types_raw, str):
            logging.warning(f"⚠️  LLM returned content_types as string: {content_types_raw}")
            content_types_raw = [content_types_raw]  # Convert single string to list
        elif not isinstance(content_types_raw, list):
            logging.warning(f"⚠️  LLM returned invalid content_types type: {type(content_types_raw)}")
            content_types_raw = []
            
        if isinstance(topics_raw, str):
            logging.warning(f"⚠️  LLM returned topics as string: {topics_raw}")
            topics_raw = [topics_raw]  # Convert single string to list
        elif not isinstance(topics_raw, list):
            logging.warning(f"⚠️  LLM returned invalid topics type: {type(topics_raw)}")
            topics_raw = []

        return {
            'structural_elements': [],  # Not needed for chunk analysis
            'content_types': [{'type': ct, 'confidence': 0.8} for ct in content_types_raw],
            'topics': [{'topic': t, 'confidence': 0.7} for t in topics_raw],
            'difficulty_indicators': difficulty_indicators,
            'metadata': metadata,
            'custom_attributes': {
                'concepts': analysis.get('concepts', []),
                'learning_approach': analysis.get('learning_approach', 'unknown'),
                'semantic_features': semantic_features,  # Preserve rich semantic data
                'difficulty': analysis.get('difficulty', 'unknown')
            }
        }
    
    def _empty_profile_dict(self, structural_map: Dict = None) -> Dict:
        """Create empty profile with structural map metadata"""
        metadata = {}
        if structural_map:
            metadata['type'] = structural_map.get('document_type', 'unknown')
            if 'document_metadata' in structural_map:
                metadata.update(structural_map['document_metadata'])
        
        return {
            'structural_elements': [],
            'content_types': [],
            'topics': [],
            'difficulty_indicators': [],
            'metadata': metadata,
            'custom_attributes': {}
        }

# Singleton instance
batch_processor = BatchPreferenceProcessor()