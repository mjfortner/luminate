# Generalized Document Intelligence Agent Design

## Overview
A flexible document intelligence system that can adapt to any user preference type and search strategy.

## Core Components

### 1. Flexible Preference Schema
```python
class UserPreference:
    preference_type: str  # "section", "content_type", "difficulty", "topic", etc.
    match_strategy: str   # "exact", "semantic", "fuzzy", "regex", "ai_classification"
    target_values: List[str]  # What to match against
    action: str           # "include", "exclude", "prioritize", "deprioritize"
    weight: float         # How strongly to apply (0.0-1.0)
    context: Dict         # Additional parameters for matching
```

### 2. Extensible Document Analysis
```python
class DocumentAnalyzer:
    def analyze_document(self, text: str) -> DocumentProfile:
        """Extract all possible searchable attributes from document"""
        return DocumentProfile(
            structural_elements=self.extract_structure(text),
            content_types=self.classify_content_types(text),
            topics=self.extract_topics(text),
            difficulty_indicators=self.assess_difficulty(text),
            metadata=self.extract_metadata(text),
            custom_attributes=self.extract_custom_attributes(text)
        )
```

### 3. Dynamic Preference Matching
```python
class PreferenceMatcher:
    def register_matcher(self, preference_type: str, matcher_func: Callable):
        """Register custom matching logic for any preference type"""
        
    def apply_preferences(self, document_profile: DocumentProfile, 
                         preferences: List[UserPreference]) -> MatchResult:
        """Apply any combination of preferences dynamically"""
```

## Examples of Generalized Preferences

### Current Use Cases (Redesigned)
```python
# Section-based preferences
UserPreference(
    preference_type="section",
    match_strategy="semantic", 
    target_values=["Chapter 1", "6.1", "Introduction"],
    action="include",
    weight=0.8
)

# Content type preferences  
UserPreference(
    preference_type="content_type",
    match_strategy="ai_classification",
    target_values=["mathematical_formulas", "proofs", "examples"],
    action="prioritize", 
    weight=0.6
)
```

### New Flexible Use Cases
```python
# Difficulty-based filtering
UserPreference(
    preference_type="difficulty",
    match_strategy="ai_assessment",
    target_values=["intermediate", "advanced"],
    action="include",
    weight=0.7,
    context={"subject": "economics", "prerequisite_level": "undergraduate"}
)

# Topic-based preferences
UserPreference(
    preference_type="topic",
    match_strategy="semantic",
    target_values=["machine learning", "neural networks", "deep learning"],
    action="prioritize",
    weight=0.9
)

# Author/Source preferences
UserPreference(
    preference_type="author",
    match_strategy="exact",
    target_values=["Smith, J.", "Johnson, K."], 
    action="prioritize",
    weight=0.5
)

# Date/Recency preferences
UserPreference(
    preference_type="publication_date",
    match_strategy="range",
    target_values=["2020-2024"],
    action="prioritize",
    weight=0.4
)

# Language/Formality preferences
UserPreference(
    preference_type="writing_style",
    match_strategy="ai_classification",
    target_values=["formal", "technical"],
    action="include",
    weight=0.6
)

# Custom domain-specific preferences
UserPreference(
    preference_type="economic_concept",
    match_strategy="regex",
    target_values=[r"elasticity.*demand", r"market.*equilibrium"],
    action="prioritize",
    weight=0.8,
    context={"field": "microeconomics"}
)
```

## Implementation Architecture

### 1. Modular Analysis Pipeline
```python
class AnalysisPipeline:
    def __init__(self):
        self.analyzers = {
            "structure": StructuralAnalyzer(),
            "content": ContentAnalyzer(), 
            "topic": TopicAnalyzer(),
            "difficulty": DifficultyAnalyzer(),
            "style": StyleAnalyzer(),
            "custom": CustomAnalyzer()
        }
    
    def add_analyzer(self, name: str, analyzer: BaseAnalyzer):
        """Add custom analyzers for domain-specific needs"""
        self.analyzers[name] = analyzer
```

### 2. Flexible Matching Strategies  
```python
class MatchingStrategies:
    @staticmethod
    def exact_match(target: str, document_element: str) -> float:
        """Exact string matching"""
        
    @staticmethod 
    def semantic_match(target: str, document_element: str) -> float:
        """Embedding-based semantic similarity"""
        
    @staticmethod
    def ai_classification(criteria: Dict, document_section: str) -> float:
        """LLM-based classification and matching"""
        
    @staticmethod
    def regex_match(pattern: str, text: str) -> float:
        """Pattern-based matching"""
        
    @staticmethod
    def fuzzy_match(target: str, text: str) -> float:
        """Fuzzy string matching"""
```

### 3. Dynamic Preference Processing
```python
class GeneralizedPreferenceProcessor:
    def process_user_input(self, raw_input: str, document_context: Dict) -> List[UserPreference]:
        """Convert natural language to structured preferences"""
        
    def apply_preferences(self, document_chunks: List[Dict], 
                         preferences: List[UserPreference]) -> List[Dict]:
        """Apply any combination of preferences to filter/rank content"""
        
    def explain_matching(self, preferences: List[UserPreference]) -> str:
        """Provide transparency on how preferences were applied"""
```

## Benefits of Generalized Approach

### 1. **Unlimited Extensibility**
- Add new preference types without code changes
- Domain-specific customization (legal docs, scientific papers, etc.)
- User-defined custom criteria

### 2. **Complex Preference Combinations**
```python
# Multiple layered preferences
preferences = [
    UserPreference("section", "semantic", ["Chapter 3"], "include", 0.9),
    UserPreference("difficulty", "ai_assessment", ["advanced"], "include", 0.7),
    UserPreference("content_type", "ai_classification", ["examples"], "prioritize", 0.6),
    UserPreference("recency", "date_range", ["2022-2024"], "prioritize", 0.4)
]
```

### 3. **Natural Language to Preferences**
```python
# "Focus on advanced examples from Chapter 3, prioritizing recent content"
# Automatically converts to multiple UserPreference objects
```

### 4. **Transparent Explainability**
- Show exactly which preferences matched
- Confidence scores for each match
- Reasoning for inclusion/exclusion decisions

## Implementation Strategy

### Phase 1: Core Framework
1. Design flexible preference schema
2. Implement base analyzers and matchers
3. Create preference processing pipeline

### Phase 2: Enhanced Analysis
1. Add AI-powered content classification
2. Implement semantic matching
3. Add custom domain analyzers

### Phase 3: User Interface
1. Natural language preference parsing
2. Preference suggestion based on document analysis
3. Interactive preference refinement

## Example Usage

```python
# User input: "I want mathematical content from Chapters 1-3, avoiding basic definitions"
processed_preferences = [
    UserPreference("content_type", "ai_classification", ["mathematical"], "prioritize", 0.8),
    UserPreference("section", "semantic", ["Chapter 1", "Chapter 2", "Chapter 3"], "include", 0.9),
    UserPreference("content_type", "ai_classification", ["definitions", "basic"], "deprioritize", 0.6)
]

# Apply to document
filtered_chunks = preference_processor.apply_preferences(all_chunks, processed_preferences)
```

This generalized approach would make the document intelligence agent infinitely more flexible and powerful for any domain or use case.