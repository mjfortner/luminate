from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from datetime import datetime

class QuizQuestion(BaseModel):
    question: str
    options: List[str]
    answer: str
    explanations: Dict[str, str]

class Flashcard(BaseModel):
    term: str
    definition: str

class SubsectionContent(BaseModel):
    title: str
    guidelines: str
    content: Optional[str] = None
    quiz: Optional[List[QuizQuestion]] = None
    flashcards: Optional[List[Flashcard]] = None
    metadata: Optional[Dict[str, Any]] = None

class CourseSection(BaseModel):
    title: str
    subsections: List[SubsectionContent]
    metadata: Optional[Dict[str, Any]] = None

class CourseData(BaseModel):
    course_title: str
    sections: List[CourseSection]

class ProgressRequest(BaseModel):
    user_id: str
    course_id: str
    section_idx: int
    subsection_idx: int
    quiz_results: List[Dict[str, Any]]

class UploadProgressResponse(BaseModel):
    progress_id: str

class ProgressUpdate(BaseModel):
    percent: int
    phase: str
    error: Optional[str] = None
    timestamp: Optional[float] = None

class QuizResult(BaseModel):
    question: str
    selected_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str

class UserProgress(BaseModel):
    sections: Dict[str, Any]
    competency_score: float
    last_updated: Optional[str] = None

class FileWithPriority(BaseModel):
    filename: str
    priority: int  # Lower number = higher priority
    
class CourseGenerationRequest(BaseModel):
    files: List[str]  # File paths or identifiers
    file_priorities: Optional[List[FileWithPriority]] = None  # Optional priority information
    progress_id: Optional[str] = None