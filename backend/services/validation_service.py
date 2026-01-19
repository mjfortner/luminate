import re
from typing import List, Dict, Set

def sanitize_title(title: str) -> str:
    """Sanitize and validate subsection/section titles"""
    if not title or not isinstance(title, str):
        return "Untitled"
    
    # Strip whitespace and limit length
    title = title.strip()[:200]  # Max 200 chars
    
    # Remove problematic characters that could break markdown
    title = re.sub(r'[#\n\r\t]', ' ', title)  # Remove markdown headers and newlines
    title = re.sub(r'[*_`\[\](){}]', '', title)  # Remove markdown formatting chars
    title = re.sub(r'\s+', ' ', title)  # Normalize whitespace
    
    # Ensure it's not empty after cleaning
    if not title.strip():
        return "Untitled"
    
    # Ensure it doesn't start/end with punctuation that could cause issues
    title = re.sub(r'^[^\w]+|[^\w]+$', '', title)
    
    return title.strip() or "Untitled"

def validate_and_clean_content(content: str, expected_title: str) -> str:
    """Validate and clean generated content for structural issues"""
    import logging
    logger = logging.getLogger(__name__)
    
    if not content or not isinstance(content, str):
        logger.warning(f"No content provided for title: {expected_title}")
        return f"## {expected_title}\n\nContent could not be generated."
    
    content = content.strip()
    
    # Convert escaped characters from JSON if needed
    if '\\n' in content:
        logger.info(f"Converting escaped characters to actual characters")
        content = content.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
    
    logger.info(f"Original content length: {len(content)} chars for title: {expected_title}")
    logger.debug(f"Original content preview: {content[:200]}...")
    
    # Ensure the content starts with the correct title
    if not content.startswith(f"## {expected_title}"):
        # Only remove the first header line, not all headers in the document
        first_line = content.split('\n')[0] if '\n' in content else content
        if re.match(r'^#+\s*', first_line):
            # Remove only the first line if it's a header
            content = '\n'.join(content.split('\n')[1:]).strip()
        content = f"## {expected_title}\n\n{content}"
    
    # Ensure content has substantial text beyond just the title
    # Simply remove the first line if it's a title, preserve everything else
    lines = content.split('\n')
    
    if lines and lines[0].strip().startswith('## '):
        # Remove only the first line if it's a title
        content_without_title = '\n'.join(lines[1:]).strip()
        logger.info(f"Removed title line, {len(lines[1:])} remaining lines")
    else:
        # If first line isn't a title, keep everything
        content_without_title = content.strip()
        logger.info(f"No title header found, keeping all content")
    
    logger.info(f"Content without title length: {len(content_without_title)} chars")
    logger.debug(f"Content without title preview: {content_without_title[:200]}...")
    
    if not content_without_title or len(content_without_title) < 50:
        logger.warning(f"Content too short ({len(content_without_title)} chars) for title: {expected_title}, using fallback")
        return f"## {expected_title}\n\nContent for this topic could not be generated from the available materials. Please refer to the original course materials for more information."
    
    # Limit total content length to prevent UI issues (increased for comprehensive coverage)
    if len(content) > 20000:  # 20KB limit (doubled for breadth and depth)
        content = content[:19900] + "...\n\n[Content truncated for display]"
    
    # Sanitize only truly dangerous content while preserving educational code blocks
    content = re.sub(r'!\[[^\]]*\]\([^)]*\)', '[Image removed]', content)  # Remove images
    content = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', content)  # Convert links to plain text
    
    # Ensure proper paragraph structure (minimum 2 lines per paragraph)
    paragraphs = content.split('\n\n')
    cleaned_paragraphs = []
    for para in paragraphs:
        para = para.strip()
        if para and not para.startswith('#'):
            # Split very long single-line paragraphs
            if len(para) > 500 and '\n' not in para:
                # Split at sentence boundaries
                sentences = re.split(r'(?<=[.!?])\s+', para)
                if len(sentences) > 1:
                    mid_point = len(sentences) // 2
                    para = ' '.join(sentences[:mid_point]) + '\n\n' + ' '.join(sentences[mid_point:])
        cleaned_paragraphs.append(para)
    
    content = '\n\n'.join(cleaned_paragraphs)
    
    # Final cleanup
    content = re.sub(r'\n{3,}', '\n\n', content)  # Normalize spacing
    
    logger.info(f"Content validation passed for title: {expected_title}")
    return content

def validate_and_clean_quiz(quiz_data: List[Dict], subsection_title: str) -> List[Dict]:
    """Validate and clean quiz questions"""
    if not quiz_data or not isinstance(quiz_data, list):
        return []
    
    cleaned_quiz = []
    for question in quiz_data:
        if not isinstance(question, dict):
            continue
        
        # Validate required fields
        if not all(key in question for key in ['question', 'options', 'answer', 'explanations']):
            continue
        
        # Clean and validate question
        q_text = str(question.get('question', '')).strip()
        if not q_text or len(q_text) < 10:
            continue
        
        # Limit question length
        q_text = q_text[:500]
        
        # Clean and validate options
        options = question.get('options', [])
        if not isinstance(options, list) or len(options) < 2:
            continue
        
        # Clean options and remove duplicates
        cleaned_options = []
        seen_options = set()
        for option in options[:4]:  # Max 4 options
            if isinstance(option, str):
                option = option.strip()[:200]  # Limit option length
                option = re.sub(r'^[A-D]\.\s*', '', option)  # Remove letter prefixes
                if option and option.lower() not in seen_options:
                    cleaned_options.append(option)
                    seen_options.add(option.lower())
        
        if len(cleaned_options) < 2:
            continue
        
        # Validate and clean answer
        answer = str(question.get('answer', '')).strip()
        answer = re.sub(r'^[A-D]\.\s*', '', answer)  # Remove letter prefix
        
        # Ensure answer matches one of the options (case-insensitive)
        answer_found = False
        for option in cleaned_options:
            if answer.lower() == option.lower():
                answer = option  # Use exact option text
                answer_found = True
                break
        
        if not answer_found:
            # Try partial matching
            for option in cleaned_options:
                if answer.lower() in option.lower() or option.lower() in answer.lower():
                    answer = option
                    answer_found = True
                    break
        
        if not answer_found:
            continue  # Skip questions where answer doesn't match any option
        
        # Clean explanations (new format with individual explanations per option)
        explanations = question.get('explanations', {})
        if not isinstance(explanations, dict):
            continue
        
        # Validate that we have explanations for all options
        cleaned_explanations = {}
        for option in cleaned_options:
            explanation = str(explanations.get(option, '')).strip()[:500]  # Limit explanation length
            if not explanation:
                # Provide default explanation if missing
                if option == answer:
                    explanation = f"This is the correct answer based on the content covered in {subsection_title}."
                else:
                    explanation = f"This option is incorrect. Please refer to the content in {subsection_title}."
            cleaned_explanations[option] = explanation
        
        cleaned_quiz.append({
            'question': q_text,
            'options': cleaned_options,
            'answer': answer,
            'explanations': cleaned_explanations
        })
    
    return cleaned_quiz[:3]  # Limit to 3 questions per subsection

def validate_and_clean_flashcards(flashcards_data: List[Dict], used_terms: Set[str]) -> List[Dict]:
    """Validate and clean flashcards"""
    if not flashcards_data or not isinstance(flashcards_data, list):
        return []
    
    cleaned_flashcards = []
    for flashcard in flashcards_data:
        if not isinstance(flashcard, dict):
            continue
        
        # Validate required fields
        term = str(flashcard.get('term', '')).strip()[:100]  # Limit term length
        definition = str(flashcard.get('definition', '')).strip()[:500]  # Limit definition length
        
        if not term or not definition:
            continue
        
        # Check for duplicates (case-insensitive)
        term_lower = term.lower()
        if term_lower in used_terms:
            continue
        
        # Sanitize term and definition
        term = re.sub(r'[#*_`\[\](){}]', '', term)  # Remove markdown chars
        definition = re.sub(r'[#*_`\[\](){}]', '', definition)  # Remove markdown chars
        
        if len(term.strip()) < 2 or len(definition.strip()) < 10:
            continue
        
        used_terms.add(term_lower)
        cleaned_flashcards.append({
            'term': term.strip(),
            'definition': definition.strip()
        })
    
    return cleaned_flashcards[:2]  # Limit to 2 flashcards per subsection