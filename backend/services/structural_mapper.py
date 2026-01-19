"""
Universal Document Structural Mapper
Provides language-agnostic, format-flexible structural analysis using Gemini 2.5 Flash
"""

import json
import re
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from services.llm_service import call_llm_async_with_retry


@dataclass
class StructuralElement:
    """Represents a structural element in the document"""
    type: str           # "chapter", "section", "subsection", "part", etc.
    title: str          # The actual title text
    numbering: str      # "1", "3.2", "III", "A", etc.
    start_pos: int      # Character position where element starts
    end_pos: int        # Character position where element ends
    level: int          # Hierarchical level (1=top level)
    parent_id: Optional[str] = None  # ID of parent element
    element_id: str = ""    # Unique identifier
    confidence: float = 1.0  # Detection confidence


class UniversalStructuralMapper:
    """Maps document structure using Gemini 2.5 Flash for full document analysis"""
    
    def __init__(self):
        self.structure_cache = {}
        
    async def map_document_structure(self, text: str, document_id: str = None, llm_logger=None) -> Dict[str, Any]:
        """
        Create complete structural map of document using Gemini 2.5 Flash
        
        Args:
            text: Full document text (can be very large due to Gemini's 1M+ context)
            document_id: Optional identifier for caching
            
        Returns:
            Dictionary containing structural hierarchy and position mappings
        """
        
        # Check cache first
        if document_id and document_id in self.structure_cache:
            print(f"📋 Using cached structural map for {document_id}")
            return self.structure_cache[document_id]
        
        print(f"🗺️  Mapping document structure using Gemini 2.5 Flash...")
        print(f"   📄 Document length: {len(text):,} characters")
        
        # Step 1: Gemini-powered structure detection (full document)
        structural_elements = await self._detect_structural_elements_gemini(text, llm_logger)
        
        # Step 2: Create hierarchical relationships
        hierarchy = self._build_hierarchy(structural_elements)
        
        # Step 3: Create position-based lookup
        position_map = self._create_position_map(structural_elements)
        
        # Step 4: Validate and refine boundaries
        refined_elements = self._refine_boundaries(structural_elements, text)
        
        # Extract document metadata from first element
        document_metadata = {
            "type": "unknown",
            "primary_purpose": "unknown",
            "content_style": "unknown", 
            "typical_use": "unknown"
        }
        if structural_elements and hasattr(structural_elements[0], 'document_metadata'):
            document_metadata = structural_elements[0].document_metadata
        
        structural_map = {
            "elements": refined_elements,
            "hierarchy": hierarchy,
            "position_map": position_map,
            "document_id": document_id,
            "total_elements": len(refined_elements),
            "document_length": len(text),
            "document_type": document_metadata["type"],
            "document_metadata": document_metadata
        }
        
        # Cache the result
        if document_id:
            self.structure_cache[document_id] = structural_map
            
        print(f"   ✅ Mapped {len(refined_elements)} structural elements with Gemini 2.5 Flash")
        return structural_map
    
    async def _detect_structural_elements_gemini(self, text: str, llm_logger=None) -> List[StructuralElement]:
        """Use Gemini 2.5 Flash to detect all structural elements in FULL document"""
        
        # No text limiting - Gemini 2.5 Flash can handle the full document!
        prompt = f"""Analyze this COMPLETE document and:
1. Classify the document type and characteristics
2. Identify ALL structural elements with their exact positions

TASK 1 - DOCUMENT CLASSIFICATION:
Analyze this document's content, structure, and style to determine:
- document_type: A clear, descriptive name (e.g., "lecture_slides", "textbook_chapter", "problem_set_with_solutions", "laboratory_manual", etc.)
- primary_purpose: The main educational purpose (e.g., "introduce_concepts", "provide_practice", "assess_knowledge", "reference_material")
- content_style: How information is presented (e.g., "bullet_points", "narrative_text", "mathematical_proofs", "step_by_step_instructions")
- typical_use: How students typically use this (e.g., "exam_preparation", "lecture_companion", "self_study", "homework_assignment")

TASK 2 - STRUCTURAL ANALYSIS:
Identify every structural element (chapters, sections, subsections, parts, headings, etc.) in this document.
For EACH element, provide:
1. Type (chapter/section/subsection/part/heading/article/etc.) - use the most specific type
2. Title (exact text, cleaned of extra whitespace)
3. Numbering (if any: "1", "3.2", "III", "A.1", etc.) - empty string if none
4. Start position (exact character index where the structural marker begins)
5. Hierarchical level (1=top level like chapters, 2=sections, 3=subsections, etc.)
6. Confidence (0.0-1.0) - how confident you are this is a structural element

IMPORTANT GUIDELINES:
- For document type: Consider writing style, formatting, content type, and typical patterns
- Work with ANY language, numbering system, or document format
- Include elements with no numbering if they are clearly structural (like "Introduction", "Conclusion")
- Be precise with character positions - count carefully from document start
- Identify parent-child relationships based on numbering and content hierarchy
- Include confidence score based on how clear the structural marker is
- Look for patterns like indentation, font changes, numbering schemes
- Don't miss structural elements that span multiple lines

DOCUMENT TEXT:
{text}"""

        try:
            print(f"   📝 Processing document text: {len(text)} characters")
            if len(text) < 100:
                print(f"   ⚠️  WARNING: Very short text content: '{text[:200]}...'")
            
            response = await call_llm_async_with_retry(
                model="gemini-2.5-flash-lite",  # Use Gemini 2.5 Flash Lite for cost-efficient structural analysis
                prompt=prompt,
                response_format="json_object",
                llm_logger=llm_logger,
                schema_type="document_intelligence"  # Use comprehensive document intelligence schema
            )
            
            result = json.loads(response) if isinstance(response, str) else response
            print(f"   🔍 AI response keys: {list(result.keys()) if isinstance(result, dict) else 'Not a dict'}")
            if isinstance(result, dict) and 'structural_elements' in result:
                print(f"   📊 Raw structural elements count: {len(result.get('structural_elements', []))}")
            
            # Extract document classification (handle both flat and nested structures)
            document_classification = result.get("document_classification", {})
            if document_classification:
                # Handle nested structure
                document_type = document_classification.get("type", "unknown")
                document_metadata = {
                    "type": document_type,
                    "primary_purpose": document_classification.get("primary_purpose", "unknown"),
                    "content_style": document_classification.get("content_style", "unknown"),
                    "typical_use": document_classification.get("typical_use", "unknown")
                }
            else:
                # Handle flat structure (fallback)
                document_type = result.get("document_type", "unknown")
                document_metadata = {
                    "type": document_type,
                    "primary_purpose": result.get("primary_purpose", "unknown"),
                    "content_style": result.get("content_style", "unknown"),
                    "typical_use": result.get("typical_use", "unknown")
                }
            
            elements = result.get("structural_elements", [])
            
            structural_elements = []
            for i, elem in enumerate(elements):
                element = StructuralElement(
                    type=elem.get("type", "unknown"),
                    title=elem.get("title", "").strip(),
                    numbering=elem.get("numbering", "").strip(),
                    start_pos=int(elem.get("start_position", 0)),  # Ensure integer
                    end_pos=int(elem.get("start_position", 0)) + len(elem.get("title", "")),  # Initial estimate
                    level=int(elem.get("level", 1)),  # Ensure integer
                    element_id=f"elem_{i}",
                    confidence=float(elem.get("confidence", 0.8))  # Ensure float
                )
                structural_elements.append(element)
            
            # Store document metadata in first element for easy access
            if structural_elements:
                structural_elements[0].document_metadata = document_metadata
            
            print(f"   🤖 Gemini 2.5 Flash classified document as: {document_type}")
            print(f"      Purpose: {document_metadata['primary_purpose']}, Style: {document_metadata['content_style']}")
            print(f"   🤖 Detected {len(structural_elements)} structural elements")
            return structural_elements
            
        except Exception as e:
            print(f"   ❌ Gemini structure detection failed: {e}")
            # Fallback to regex-based detection
            return self._fallback_structure_detection(text)
    
    def _fallback_structure_detection(self, text: str) -> List[StructuralElement]:
        """Fallback structure detection using enhanced regex patterns"""
        
        print(f"   ⚠️  Using enhanced fallback regex detection")
        
        elements = []
        patterns = [
            # Enhanced structural patterns for various formats
            (r'(?i)(?:^|\n)\s*(chapter|part|section|subsection|article|unit|lesson)\s*([0-9IVXLCDMivxlcdm]+(?:\.[0-9]+)*)[:\s\.]*(.+?)(?=\n|$)', 
             "structural"),
            (r'(?i)(?:^|\n)\s*([0-9]+(?:\.[0-9]+)*)[:\s\.]+(.+?)(?=\n|$)', 
             "numbered"),
            (r'(?i)(?:^|\n)\s*(#{1,6})\s*(.+?)(?=\n|$)', 
             "markdown"),
            (r'(?i)(?:^|\n)\s*([IVXLCDM]+)\.\s*(.+?)(?=\n|$)',
             "roman"),
            (r'(?i)(?:^|\n)\s*([A-Z])\.\s*(.+?)(?=\n|$)',
             "letter"),
            # Common structural headings without numbering
            (r'(?i)(?:^|\n)\s*(introduction|conclusion|summary|abstract|references|bibliography|appendix|index)\s*(?=\n|$)',
             "common_structural"),
        ]
        
        element_id = 0
        for pattern, pattern_type in patterns:
            matches = list(re.finditer(pattern, text, re.MULTILINE))
            
            for match in matches:
                if pattern_type == "structural":
                    elem_type = match.group(1).lower()
                    numbering = match.group(2)
                    title = match.group(3).strip()
                    level = len(numbering.split('.')) if '.' in numbering else 1
                elif pattern_type == "numbered":
                    elem_type = "section"
                    numbering = match.group(1)
                    title = match.group(2).strip()
                    level = len(numbering.split('.'))
                elif pattern_type == "markdown":
                    elem_type = "heading"
                    numbering = ""
                    title = match.group(2).strip()
                    level = len(match.group(1))
                elif pattern_type in ["roman", "letter"]:
                    elem_type = "section"
                    numbering = match.group(1)
                    title = match.group(2).strip()
                    level = 1
                elif pattern_type == "common_structural":
                    elem_type = "section"
                    numbering = ""
                    title = match.group(1).strip()
                    level = 1
                else:
                    continue
                
                element = StructuralElement(
                    type=elem_type,
                    title=title,
                    numbering=numbering,
                    start_pos=match.start(),
                    end_pos=match.end(),
                    level=level,
                    element_id=f"elem_{element_id}",
                    confidence=0.7  # Moderate confidence for regex
                )
                elements.append(element)
                element_id += 1
        
        return elements
    
    def _build_hierarchy(self, elements: List[StructuralElement]) -> Dict[str, Any]:
        """Build hierarchical relationships between elements"""
        
        # Sort elements by position
        sorted_elements = sorted(elements, key=lambda x: x.start_pos)
        
        hierarchy = {
            "root": [],
            "children": {},
            "parents": {}
        }
        
        # Build parent-child relationships
        for i, current in enumerate(sorted_elements):
            parent_found = False
            
            # Look backward for parent (higher level, earlier position)
            for j in range(i - 1, -1, -1):
                potential_parent = sorted_elements[j]
                
                if potential_parent.level < current.level:
                    # Found parent
                    current.parent_id = potential_parent.element_id
                    parent_found = True
                    
                    # Add to hierarchy
                    if potential_parent.element_id not in hierarchy["children"]:
                        hierarchy["children"][potential_parent.element_id] = []
                    hierarchy["children"][potential_parent.element_id].append(current.element_id)
                    hierarchy["parents"][current.element_id] = potential_parent.element_id
                    break
            
            if not parent_found:
                # Root level element
                hierarchy["root"].append(current.element_id)
        
        return hierarchy
    
    def _create_position_map(self, elements: List[StructuralElement]) -> Dict[int, str]:
        """Create mapping from character positions to structural elements"""
        
        position_map = {}
        
        # Sort elements by start position
        sorted_elements = sorted(elements, key=lambda x: x.start_pos)
        
        # Map each position range to element ID
        for i, element in enumerate(sorted_elements):
            # Determine end position intelligently
            if i < len(sorted_elements) - 1:
                next_element = sorted_elements[i + 1]
                # End where next element of same or higher level begins
                if next_element.level <= element.level:
                    end_pos = next_element.start_pos
                else:
                    # Find next sibling or ancestor
                    end_pos = element.start_pos + 5000  # Default span
                    for j in range(i + 1, len(sorted_elements)):
                        if sorted_elements[j].level <= element.level:
                            end_pos = sorted_elements[j].start_pos
                            break
            else:
                end_pos = element.start_pos + 50000  # Last element gets large span
            
            element.end_pos = end_pos
            
            # Map every 50 characters to this element for efficient lookup
            for pos in range(element.start_pos, end_pos, 50):
                position_map[pos] = element.element_id
        
        return position_map
    
    def _refine_boundaries(self, elements: List[StructuralElement], text: str) -> List[StructuralElement]:
        """Refine element boundaries based on content analysis"""
        
        # Sort by position
        sorted_elements = sorted(elements, key=lambda x: x.start_pos)
        
        # Refine end positions more intelligently
        for i, element in enumerate(sorted_elements):
            if i < len(sorted_elements) - 1:
                next_element = sorted_elements[i + 1]
                
                # If next element is at same or higher level, current ends there
                if next_element.level <= element.level:
                    element.end_pos = next_element.start_pos
                else:
                    # Look for next element at same or higher level
                    for j in range(i + 1, len(sorted_elements)):
                        if sorted_elements[j].level <= element.level:
                            element.end_pos = sorted_elements[j].start_pos
                            break
                    else:
                        # No next element found, extend based on document structure
                        remaining_text = len(text) - element.start_pos
                        element.end_pos = min(len(text), element.start_pos + max(5000, remaining_text // 2))
            else:
                # Last element extends to end of document
                element.end_pos = len(text)
        
        return sorted_elements
    
    def find_containing_structures(self, position: int, structural_map: Dict[str, Any]) -> Dict[str, Dict]:
        """Find all structural elements that contain a given position"""
        
        elements = structural_map["elements"]
        containing_structures = {}
        
        # Find all elements that contain this position
        for element in elements:
            if element.start_pos <= position <= element.end_pos:
                containing_structures[element.type] = {
                    "title": element.title,
                    "numbering": element.numbering,
                    "level": element.level,
                    "element_id": element.element_id,
                    "confidence": element.confidence,
                    "start_pos": element.start_pos,
                    "end_pos": element.end_pos
                }
        
        return containing_structures
    
    def get_hierarchical_path(self, element_id: str, structural_map: Dict[str, Any]) -> List[str]:
        """Get the full hierarchical path for an element"""
        
        hierarchy = structural_map["hierarchy"]
        elements = {e.element_id: e for e in structural_map["elements"]}
        path = []
        
        current_id = element_id
        while current_id and current_id in elements:
            element = elements[current_id]
            path_item = element.numbering if element.numbering else element.title
            path.insert(0, path_item)
            
            # Move to parent
            current_id = hierarchy["parents"].get(current_id)
        
        return path
    
    def find_elements_by_preference(self, preference: str, structural_map: Dict[str, Any]) -> List[StructuralElement]:
        """Find structural elements that match a preference"""
        
        elements = structural_map["elements"]
        matching_elements = []
        
        preference_lower = preference.lower()
        
        for element in elements:
            # Check various matching criteria
            if (preference_lower in element.title.lower() or
                preference_lower in element.numbering.lower() or
                preference_lower in element.type.lower()):
                matching_elements.append(element)
        
        return matching_elements


# Global instance
structural_mapper = UniversalStructuralMapper()