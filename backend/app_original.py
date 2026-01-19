from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from unstructured.partition.pdf import partition_pdf
from unstructured.chunking.title import chunk_by_title
from semchunk.semchunk import chunk
import nltk
nltk.download('averaged_perceptron_tagger_eng')
nltk.download('punkt_tab')
import spacy
from openai import OpenAI
import anthropic
import google.generativeai as genai
import json
import os
from dotenv import load_dotenv
import asyncio
import time
import chromadb
from sentence_transformers import SentenceTransformer
from typing import List, Dict, Any, Optional, Tuple
import uuid
import re
from datetime import datetime
import threading
from fastapi import Request
from fastapi.responses import StreamingResponse
from fastapi import Form
import torch  # For device detection
import math # For math.ceil
import logging

# Suppress tokenizer parallelism warning
import os
os.environ["TOKENIZERS_PARALLELISM"] = "false"

# Setup comprehensive logging
def setup_logging():
    """Setup logging to both console and file"""
    # Create logs directory if it doesn't exist
    os.makedirs("logs", exist_ok=True)
    
    # Create a unique log file for this session
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = f"logs/course_generation_{timestamp}.log"
    
    # Configure main logging (goes to both console and file)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filename, mode='w'),
            logging.StreamHandler()  # Also log to console
        ]
    )
    
    # Create a custom logger for LLM interactions (file only)
    llm_logger = logging.getLogger('llm_interactions')
    llm_logger.setLevel(logging.INFO)
    
    # Prevent LLM logger from propagating to console
    llm_logger.propagate = False
    
    # Create file handler for LLM interactions
    llm_log_filename = f"logs/llm_calls_{timestamp}.log"
    llm_file_handler = logging.FileHandler(llm_log_filename, mode='w')
    llm_file_handler.setLevel(logging.INFO)
    
    # Create formatter for LLM interactions
    llm_formatter = logging.Formatter('%(asctime)s - %(message)s')
    llm_file_handler.setFormatter(llm_formatter)
    
    # Add handler to LLM logger (file only, no console)
    llm_logger.addHandler(llm_file_handler)
    
    logging.info(f"🔧 Logging initialized - Course generation log: {log_filename}")
    logging.info(f"🔧 LLM interactions log: {llm_log_filename}")
    
    return llm_logger

# Initialize logging
llm_logger = setup_logging()

# Load environment variables from .env file
load_dotenv()

# Initialize NLP libraries for semantic chunking
try:
    # Download required NLTK data
    nltk.download('punkt', quiet=True)
    nltk.download('stopwords', quiet=True)
    nltk.download('wordnet', quiet=True)
    
    # Initialize spaCy model (using small English model for efficiency)
    try:
        nlp = spacy.load("en_core_web_sm")
    except OSError:
        print("⚠️  spaCy English model not found. Installing...")
        import subprocess
        subprocess.run(["python", "-m", "spacy", "download", "en_core_web_sm"], check=True)
        nlp = spacy.load("en_core_web_sm")
    
    print("✅ NLP libraries initialized successfully")
except Exception as e:
    print(f"⚠️  Warning: Could not initialize NLP libraries: {e}")
    nlp = None

# Model Configuration for optimal quality/cost balance
MODEL_CONFIG = {
    # Current - prioritizing Gemini 2.5 Pro for large context handling
    "structure_generation": "gemini-2.5-pro",  # First choice: 1M+ context, handles large docs well
    "structure_fallback_1": "claude-4-sonnet-20250514",  # Second choice: fast and reliable
    "structure_fallback_2": "gpt-4o",  # Final fallback: reliable but more expensive
    "content_generation": "claude-4-sonnet-20250514",      # Upgraded to full GPT-4o for highest content quality
    "quiz_generation": "gpt-4o",    # Keep efficient for quiz generation
    "emergency_fallback": "gpt-3.5-turbo",    # Last resort if rate limited
}

# Provider configuration for multi-model support
PROVIDER_CONFIG = {
    "openai": {
        "api_key": os.getenv("OPENAI_API_KEY"),
        "base_url": "https://api.openai.com/v1"
    },
    "anthropic": {
        "api_key": os.getenv("ANTHROPIC_API_KEY"),
        "base_url": "https://api.anthropic.com"
    },
    "google": {
        "api_key": os.getenv("GOOGLE_API_KEY"),
        "base_url": "https://generativelanguage.googleapis.com"
    }
}

# Model to provider mapping
MODEL_PROVIDER_MAP = {
    # OpenAI models
    "gpt-4o": "openai",
    "gpt-4o-mini": "openai", 
    "gpt-3.5-turbo": "openai",
    "o3": "openai",
    "o4-mini": "openai",
    
    # Anthropic models
    "claude-3-5-sonnet-20241022": "anthropic",
    "claude-3-5-opus-20240229": "anthropic",
    "claude-3-5-haiku-20240307": "anthropic",
    "claude-4-opus-20250514": "anthropic",
    "claude-4-sonnet-20250514": "anthropic",
    
    # xAI models
    "grok-4": "xai",
    
    # Google models
    "gemini-1.5-pro": "google",
    "gemini-1.5-flash": "google",
    "gemini-2.5-pro": "google",
}

def get_provider_for_model(model: str) -> str:
    """Determine which provider to use for a given model"""
    return MODEL_PROVIDER_MAP.get(model, "openai")  # Default to OpenAI if unknown

def call_openai_llm(model: str, prompt: str, response_format: str = "json_object", system_message: Optional[str] = None):
    """Call OpenAI API"""
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise Exception("OPENAI_API_KEY environment variable not set")
        
        client = OpenAI(api_key=api_key, timeout=20.0)
        
        # Determine system message and response format
        if system_message is None:
            if response_format == "text":
                system_message = "You are a helpful teacher that creates educational content. Always respond with clean, well-formatted text without any JSON structure, quotes, or extra formatting."
            else:
                system_message = "You are a helpful teacher that generates structured JSON objects for building comprehensive courses."
        
        if response_format == "text":
            response_format_param = {"type": "text"}
        else:
            response_format_param = {"type": "json_object"}
        
        params = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_message},
                {"role": "user", "content": prompt}
            ],
            "response_format": response_format_param,
            "max_tokens": 4000,
        }
        
        response = client.chat.completions.create(**params)
        
        # Extract rate limit information from headers
        rate_limit_info = {
            "requests_remaining": getattr(response, 'headers', {}).get('x-ratelimit-remaining-requests', None),
            "tokens_remaining": getattr(response, 'headers', {}).get('x-ratelimit-remaining-tokens', None),
            "reset_time": getattr(response, 'headers', {}).get('x-ratelimit-reset-requests', None),
            "reset_tokens": getattr(response, 'headers', {}).get('x-ratelimit-reset-tokens', None)
        }
        
        content = response.choices[0].message.content
        return content, rate_limit_info
        
    except Exception as e:
        raise e

def call_anthropic_llm(model: str, prompt: str, response_format: str = "json_object", system_message: Optional[str] = None):
    """Call Anthropic API"""
    try:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise Exception("ANTHROPIC_API_KEY environment variable not set")
        
        # Use longer timeout for structure generation models
        timeout = 120.0 if any(x in model for x in ["claude-4-opus", "claude-4-sonnet", "gemini"]) else 30.0
        client = anthropic.Anthropic(api_key=api_key, timeout=timeout)
        
        # Determine system message
        if system_message is None:
            if response_format == "text":
                system_message = "You are a helpful teacher that creates educational content. Always respond with clean, well-formatted text without any JSON structure, quotes, or extra formatting."
            else:
                system_message = "You are a helpful teacher that generates structured JSON objects for building comprehensive courses."
        
        # Anthropic doesn't have response_format parameter like OpenAI
        # We need to handle JSON formatting in the prompt for JSON responses
        if response_format == "json_object":
            # Add JSON formatting instruction to the prompt
            formatted_prompt = f"{prompt}\n\nPlease respond with valid JSON only, no additional text or formatting."
        else:
            formatted_prompt = prompt
        
        params = {
            "model": model,
            "max_tokens": 4000,
            "system": system_message,
            "messages": [
                {"role": "user", "content": formatted_prompt}
            ]
        }
        
        response = client.messages.create(**params)
        
        # Anthropic doesn't provide rate limit info in the same way
        rate_limit_info = {
            "requests_remaining": None,
            "tokens_remaining": None,
            "reset_time": None,
            "reset_tokens": None
        }
        
        content = response.content[0].text
        return content, rate_limit_info
        
    except Exception as e:
        raise e

def call_google_llm(model: str, prompt: str, response_format: str = "json_object", system_message: Optional[str] = None):
    """Call Google Gemini API"""
    try:
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise Exception("GOOGLE_API_KEY environment variable not set")
        
        # Determine system message
        if system_message is None:
            if response_format == "text":
                system_message = "You are a helpful teacher that creates educational content. Always respond with clean, well-formatted text without any JSON structure, quotes, or extra formatting."
            else:
                system_message = "You are a helpful teacher that generates structured JSON objects for building comprehensive courses."
        
        # Google Gemini doesn't have system messages in the same way
        # We need to include the system message in the prompt
        if response_format == "json_object":
            formatted_prompt = f"{system_message}\n\n{prompt}\n\nPlease respond with valid JSON only, no additional text or formatting."
        else:
            formatted_prompt = f"{system_message}\n\n{prompt}"
        
        # Configure API key and get the model
        genai.configure(api_key=api_key)  # type: ignore
        gemini_model = genai.GenerativeModel(model)  # type: ignore
        
        # Generate content (timeout is handled by asyncio.wait_for in the calling function)
        response = gemini_model.generate_content(formatted_prompt)
        
        # Google doesn't provide rate limit info in the same way
        rate_limit_info = {
            "requests_remaining": None,
            "tokens_remaining": None,
            "reset_time": None,
            "reset_tokens": None
        }
        
        content = response.text
        return content, rate_limit_info
        
    except Exception as e:
        raise e

# Setup
app = FastAPI()

# Allows frontend (running on localhost:3000) to make requests to backend (running on localhost:8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Course storage
COURSES_FILE = "courses.json"
USER_PROGRESS_FILE = "user_progress.json"

# Load courses from JSON file
def load_courses() -> Dict[str, Any]:
    """Load courses from JSON file"""
    if os.path.exists(COURSES_FILE):
        try:
            with open(COURSES_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"❌ Error loading courses: {e}")
    return {"courses": {}}

# Save courses to JSON file
def save_courses(courses_data: Dict[str, Any]):
    """Save courses to JSON file"""
    try:
        with open(COURSES_FILE, 'w') as f:
            json.dump(courses_data, f, indent=2)
        print(f"✅ Saved courses to {COURSES_FILE}")
    except Exception as e:
        print(f"❌ Error saving courses: {e}")

# Load user progress from JSON file
def load_user_progress() -> Dict[str, Any]:
    """Load user progress from JSON file"""
    if os.path.exists(USER_PROGRESS_FILE):
        try:
            with open(USER_PROGRESS_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"❌ Error loading user progress: {e}")
    return {"users": {}}

# Save user progress to JSON file
def save_user_progress(progress_data: Dict[str, Any]):
    """Save user progress to JSON file"""
    try:
        with open(USER_PROGRESS_FILE, 'w') as f:
            json.dump(progress_data, f, indent=2)
        print(f"✅ Saved user progress to {USER_PROGRESS_FILE}")
    except Exception as e:
        print(f"❌ Error saving user progress: {e}")

# Calculate subsection competency score
def calculate_subsection_competency(quiz_results: List[Dict[str, Any]]) -> float:
    """Calculate competency score for a subsection based on quiz results"""
    if not quiz_results:
        return 0.0
    
    correct_answers = sum(1 for result in quiz_results if result.get("is_correct", False))
    total_questions = len(quiz_results)
    
    return (correct_answers / total_questions) * 100.0 if total_questions > 0 else 0.0

# Calculate section competency score
def calculate_section_competency(subsection_scores: List[float], total_subsections: int = 0) -> float:
    """Calculate competency score for a section based on subsection scores"""
    if total_subsections == 0:
        return 0.0
    
    # If we have fewer scores than total subsections, pad with zeros
    while len(subsection_scores) < total_subsections:
        subsection_scores.append(0.0)
    
    return sum(subsection_scores) / total_subsections

# Calculate course competency score
def calculate_course_competency(section_scores: List[float], total_sections: int = 0) -> float:
    """Calculate competency score for the entire course based on section scores"""
    if total_sections == 0:
        return 0.0
    
    # If we have fewer scores than total sections, pad with zeros
    while len(section_scores) < total_sections:
        section_scores.append(0.0)
    
    return sum(section_scores) / total_sections

# Update user quiz progress
def update_quiz_progress(user_id: str, course_id: str, section_idx: int, subsection_idx: int, quiz_results: List[Dict[str, Any]]):
    """Update user's quiz progress for a specific subsection"""
    print(f"🔄 Updating quiz progress...")
    print(f"  User ID: {user_id}")
    print(f"  Course ID: {course_id}")
    print(f"  Section: {section_idx}")
    print(f"  Subsection: {subsection_idx}")
    print(f"  Quiz results: {quiz_results}")
    
    progress_data = load_user_progress()
    print(f"  Loaded progress data: {progress_data}")
    
    # Initialize user if not exists
    if user_id not in progress_data["users"]:
        progress_data["users"][user_id] = {"courses": {}}
        print(f"  Created new user: {user_id}")
    
    # Initialize course if not exists
    if course_id not in progress_data["users"][user_id]["courses"]:
        progress_data["users"][user_id]["courses"][course_id] = {
            "sections": {},
            "last_updated": datetime.now().isoformat()
        }
        print(f"  Created new course: {course_id}")
    
    # Initialize section if not exists
    if str(section_idx) not in progress_data["users"][user_id]["courses"][course_id]["sections"]:
        progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)] = {
            "subsections": {},
            "competency_score": 0.0
        }
        print(f"  Created new section: {section_idx}")
    
    # Update subsection progress
    subsection_key = str(subsection_idx)
    subsection_competency = calculate_subsection_competency(quiz_results)
    print(f"  Calculated subsection competency: {subsection_competency}")
    
    progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)]["subsections"][subsection_key] = {
        "quiz_results": quiz_results,
        "competency_score": subsection_competency,
        "last_updated": datetime.now().isoformat()
    }
    
    # Recalculate section competency
    section = progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)]
    
    # Get total subsections for this section from course data
    courses_data = load_courses()
    total_subsections = 0
    if course_id in courses_data["courses"]:
        course_data = courses_data["courses"][course_id]["data"]
        if section_idx < len(course_data["sections"]):
            total_subsections = len(course_data["sections"][section_idx]["subsections"])
    
    # Create a list of all subsection scores, with 0.0 for uncompleted ones
    all_subsection_scores = [0.0] * total_subsections
    for subsection_key, subsection_data in section["subsections"].items():
        subsection_idx = int(subsection_key)
        if subsection_idx < total_subsections:
            all_subsection_scores[subsection_idx] = subsection_data["competency_score"]
    
    section["competency_score"] = calculate_section_competency(all_subsection_scores, total_subsections)
    print(f"  Calculated section competency: {section['competency_score']} (total subsections: {total_subsections}, scores: {all_subsection_scores})")
    
    # Recalculate course competency
    course = progress_data["users"][user_id]["courses"][course_id]
    
    # Get total sections for this course
    total_sections = 0
    if course_id in courses_data["courses"]:
        course_data = courses_data["courses"][course_id]["data"]
        total_sections = len(course_data["sections"])
    
    # Create a list of all section scores, with 0.0 for uncompleted ones
    all_section_scores = [0.0] * total_sections
    for section_key, section_data in course["sections"].items():
        section_idx = int(section_key)
        if section_idx < total_sections:
            all_section_scores[section_idx] = section_data["competency_score"]
    
    course["competency_score"] = calculate_course_competency(all_section_scores, total_sections)
    print(f"  Calculated course competency: {course['competency_score']} (total sections: {total_sections}, scores: {all_section_scores})")
    
    # Update last updated timestamp
    course["last_updated"] = datetime.now().isoformat()
    
    save_user_progress(progress_data)
    print(f"  Progress saved successfully")
    
    return progress_data["users"][user_id]["courses"][course_id]

# Get user progress for a course
def get_user_course_progress(user_id: str, course_id: str) -> Dict[str, Any]:
    """Get user's progress for a specific course"""
    progress_data = load_user_progress()
    
    if user_id not in progress_data["users"]:
        return {"sections": {}, "competency_score": 0.0, "last_updated": None}
    
    if course_id not in progress_data["users"][user_id]["courses"]:
        return {"sections": {}, "competency_score": 0.0, "last_updated": None}
    
    return progress_data["users"][user_id]["courses"][course_id]

# Get user progress for a specific subsection
def get_user_subsection_progress(user_id: str, course_id: str, section_idx: int, subsection_idx: int) -> Dict[str, Any]:
    """Get user's progress for a specific subsection"""
    course_progress = get_user_course_progress(user_id, course_id)
    
    section_key = str(section_idx)
    subsection_key = str(subsection_idx)
    
    if section_key not in course_progress["sections"]:
        return {"quiz_results": [], "competency_score": 0.0, "last_updated": None}
    
    if subsection_key not in course_progress["sections"][section_key]["subsections"]:
        return {"quiz_results": [], "competency_score": 0.0, "last_updated": None}
    
    return course_progress["sections"][section_key]["subsections"][subsection_key]

# Add a new course to storage
def add_course(course_id: str, course_data: Dict[str, Any]):
    """Add a new course to storage"""
    courses_data = load_courses()
    courses_data["courses"][course_id] = {
        "id": course_id,
        "title": course_data.get("course_title", "Untitled Course"),
        "created_at": datetime.now().isoformat(),
        "sections_count": len(course_data.get("sections", [])),
        "subsections_count": sum(len(s.get("subsections", [])) for s in course_data.get("sections", [])),
        "data": course_data
    }
    save_courses(courses_data)
    return courses_data["courses"][course_id]

# Initialize embedding model (runs locally, no API cost) - this is a local model that is used to generate embeddings for the course
try:
    device = 'mps' if torch.backends.mps.is_available() else 'cpu'
    embedding_model = SentenceTransformer('all-MiniLM-L12-v2', device=device)
    print(f"✅ Embedding model loaded on {device}")
except Exception as e:
    print(f"❌ Failed to load embedding model: {e}")
    embedding_model = None

# Initialize ChromaDB client - this is a vector database that is used to store the course data
try:
    # Use persistent storage instead of in-memory
    chroma_client = chromadb.PersistentClient(path="./chroma_db")
    print("✅ ChromaDB client initialized successfully (persistent storage)")
except Exception as e:
    print(f"❌ Failed to initialize ChromaDB: {e}")
    chroma_client = None

# CourseVectorDB class - this is a class that is used to store the course data in the vector database
class CourseVectorDB:
    def __init__(self, course_id: str):
        if not chroma_client:
            raise HTTPException(status_code=500, detail="Vector database not available")
        if not embedding_model:
            raise HTTPException(status_code=500, detail="Embedding model not available")
        
        # Sanitize course_id for security
        self.course_id = re.sub(r'[^a-zA-Z0-9_-]', '_', str(course_id))
        self.collection_name = f"course_{self.course_id}"
        
        try:
            # Create collection with proper configuration
            self.collection = chroma_client.create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"}
            )
            print(f"✅ Created vector collection: {self.collection_name}")
        except Exception as e:
            print(f"❌ Failed to create collection {self.collection_name}: {e}")
            raise HTTPException(status_code=500, detail="Failed to create vector database collection")
        
    def store_chunks(self, chunks: List[str], metadata: List[Dict] | None = None):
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
                    valid_metadata.append(metadata[i])
                else:
                    valid_metadata.append({"chunk_id": len(valid_chunks) - 1})
        
        if not valid_chunks:
            print("⚠️  No valid chunks to store")
            return
            
        print(f"🔄 Generating embeddings for {len(valid_chunks)} chunks...")
        
        try:
            # Generate embeddings locally (no API cost)
            if embedding_model:
                embeddings = embedding_model.encode(valid_chunks, show_progress_bar=True)
            else:
                raise HTTPException(status_code=500, detail="Embedding model not available")
            
            # Store in vector DB with unique IDs
            ids = [f"chunk_{uuid.uuid4().hex[:8]}_{i}" for i in range(len(valid_chunks))]
            
            self.collection.add(
                documents=valid_chunks,
                embeddings=[embedding.tolist() for embedding in embeddings],
                ids=ids,
                metadatas=valid_metadata
            )
            print(f"✅ Stored {len(valid_chunks)} chunks in vector database")
            
        except Exception as e:
            print(f"❌ Failed to store chunks: {e}")
            raise HTTPException(status_code=500, detail="Failed to store content in vector database")
    
    def query_relevant_chunks(self, query: str, top_k: int = 5) -> List[str]:
        """Find most relevant chunks for a query"""
        if not query or not query.strip():
            return []
            
        # Sanitize and validate query
        query = query.strip()[:1000]  # Limit query length for security
        top_k = min(max(1, top_k), 50)  # Limit between 1 and 50
        
        try:
            if embedding_model:
                query_embeddings = embedding_model.encode([query])
            else:
                raise HTTPException(status_code=500, detail="Embedding model not available")
            results = self.collection.query(
                query_embeddings=[query_embedding.tolist() for query_embedding in query_embeddings],
                n_results=top_k
            )
            
            documents = results['documents'][0] if results['documents'] else []
            print(f"🔍 Found {len(documents)} relevant chunks for query: '{query[:50]}...'")
            return documents
            
        except Exception as e:
            print(f"❌ Failed to query chunks: {e}")
            return []
    
    def cleanup(self):
        """Clean up the collection"""
        try:
            if chroma_client:
                chroma_client.delete_collection(self.collection_name)
            else:
                raise HTTPException(status_code=500, detail="ChromaDB client not available")
            print(f"🧹 Cleaned up vector collection: {self.collection_name}")
        except Exception as e:
            print(f"⚠️  Failed to cleanup collection {self.collection_name}: {e}")

# Call LLM synchronously with rate limit tracking
def call_llm_sync(model, prompt, response_format="json_object"):
    try:
        # Determine which provider to use for this model
        provider = get_provider_for_model(model)
        
        # Log the input using the global llm_logger
        global llm_logger
        if llm_logger:
            llm_logger.info("=" * 80)
            llm_logger.info("🤖 LLM CALL START")
            llm_logger.info(f"Model: {model}")
            llm_logger.info(f"Provider: {provider}")
            llm_logger.info(f"Response Format: {response_format}")
            llm_logger.info(f"Prompt Length: {len(prompt)} characters")
            llm_logger.info("=" * 80)
            llm_logger.info("PROMPT:")
            llm_logger.info(prompt)
            llm_logger.info("=" * 80)
        
        # Call the appropriate provider
        if provider == "anthropic":
            content, rate_limit_info = call_anthropic_llm(model, prompt, response_format)
        elif provider == "openai":
            content, rate_limit_info = call_openai_llm(model, prompt, response_format)
        elif provider == "google":
            content, rate_limit_info = call_google_llm(model, prompt, response_format)
        else:
            # Default to OpenAI for unknown providers
            content, rate_limit_info = call_openai_llm(model, prompt, response_format)
        
        # Log the raw output
        if llm_logger:
            llm_logger.info("🤖 LLM RAW OUTPUT:")
            llm_logger.info(f"Raw Content: {repr(content)}")
            llm_logger.info(f"Content Length: {len(content)} chars")
            llm_logger.info(f"Rate Limit Info: {rate_limit_info}")
        
        # Clean the content if it's text format
        if response_format == "text" and content:
            if llm_logger:
                llm_logger.info("🤖 CLEANING TEXT CONTENT:")
                llm_logger.info(f"Before cleaning: {repr(content)}")
            
            # Remove any JSON-like structures
            content = content.strip()
            # Remove JSON wrapper if present
            if content.startswith('{"') and content.endswith('"}'):
                try:
                    import json
                    parsed = json.loads(content)
                    if isinstance(parsed, dict) and "paragraph" in parsed:
                        content = parsed["paragraph"]
                        if llm_logger:
                            llm_logger.info(f"Extracted from JSON: {repr(content)}")
                except:
                    if llm_logger:
                        llm_logger.info("Failed to parse JSON wrapper")
                    pass
            # Remove any remaining JSON artifacts
            content = re.sub(r'^\s*{[^}]*"paragraph":\s*"', '', content)
            content = re.sub(r'"\s*}\s*$', '', content)
            content = re.sub(r'{\s*"paragraph":\s*"([^"]*)"[^}]*}', r'\1', content)
            
            if llm_logger:
                llm_logger.info(f"After cleaning: {repr(content)}")
        
        if llm_logger:
            llm_logger.info("🤖 FINAL OUTPUT:")
            llm_logger.info(content)
            llm_logger.info(f"🤖 OUTPUT LENGTH: {len(content)} chars")
            llm_logger.info("🤖 LLM CALL END")
            llm_logger.info("=" * 80)
        
        return content, rate_limit_info
        
    except Exception as e:
        if llm_logger:
            llm_logger.error(f"❌ LLM API error: {e}")
            llm_logger.error(f"❌ Error type: {type(e).__name__}")
            llm_logger.error(f"❌ Full error details: {str(e)}")
            llm_logger.info("🤖 LLM CALL END (ERROR)")
            llm_logger.info("=" * 80)
        raise e

# Global rate limit tracking
rate_limit_state = {
    "last_request_time": 0,
    "min_interval": 0.1,  # Minimum 100ms between requests
    "requests_remaining": None,
    "tokens_remaining": None,
    "reset_time": None
}

# Call LLM asynchronously with dynamic rate limit adjustment
async def call_llm_async_with_retry(model, prompt, response_format="json_object", max_retries=3):
    """Call LLM with dynamic rate limit adjustment"""
    global rate_limit_state
    
    for attempt in range(max_retries):
        try:
            # Check if we need to wait based on rate limits
            current_time = time.time()
            time_since_last = current_time - rate_limit_state["last_request_time"]
            
            if time_since_last < rate_limit_state["min_interval"]:
                wait_time = rate_limit_state["min_interval"] - time_since_last
                print(f"    ⏳ Rate limit: waiting {wait_time:.2f}s before next request")
                await asyncio.sleep(wait_time)
            
            loop = asyncio.get_event_loop()
            result, rate_limit_info = await loop.run_in_executor(
                None, call_llm_sync, model, prompt, response_format
            )
            
            # Update rate limit state
            rate_limit_state["last_request_time"] = time.time()
            
            # Update rate limit information if available
            if rate_limit_info["requests_remaining"] is not None:
                rate_limit_state["requests_remaining"] = int(rate_limit_info["requests_remaining"])
                print(f"    📊 Rate limit: {rate_limit_state['requests_remaining']} requests remaining")
                
                # Adjust minimum interval based on remaining requests
                if rate_limit_state["requests_remaining"] < 5:
                    rate_limit_state["min_interval"] = 2.0  # 2 seconds if running low
                elif rate_limit_state["requests_remaining"] < 10:
                    rate_limit_state["min_interval"] = 1.0  # 1 second if moderate
                else:
                    rate_limit_state["min_interval"] = 0.1  # 100ms if plenty remaining
            
            if rate_limit_info["reset_time"] is not None:
                rate_limit_state["reset_time"] = int(rate_limit_info["reset_time"])
            
            return result
            
        except Exception as e:
            error_msg = str(e).lower()
            print(f"    ❌ LLM call attempt {attempt + 1}/{max_retries} failed: {e}")
            
            if "timeout" in error_msg or "timed out" in error_msg:
                print(f"    ⏰ Timeout detected, attempt {attempt + 1}/{max_retries}")
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 2  # Exponential backoff: 2s, 4s, 6s
                    print(f"    ⏳ Waiting {wait_time}s before retry...")
                    await asyncio.sleep(wait_time)
                else:
                    print(f"    ❌ All {max_retries} attempts timed out")
                    raise e
            elif "rate_limit" in error_msg and attempt < max_retries - 1:
                # Extract wait time from error message if possible
                wait_time = 2.0  # Default wait time
                
                # Try to extract specific wait time from error
                if "retry after" in error_msg:
                    try:
                        # Look for patterns like "retry after X seconds"
                        import re
                        match = re.search(r'retry after (\d+)', error_msg)
                        if match:
                            wait_time = int(match.group(1))
                    except:
                        pass
                
                print(f"    ⚠️  Rate limit hit, waiting {wait_time}s (attempt {attempt + 1}/{max_retries})")
                await asyncio.sleep(wait_time)
                
                # Increase minimum interval after rate limit
                rate_limit_state["min_interval"] = min(rate_limit_state["min_interval"] * 1.5, 5.0)
            else:
                print(f"    ❌ Non-retryable error: {e}")
                raise e
                
    raise Exception(f"Failed after {max_retries} retries")

# Semantic chunker function removed - using semchunk directly

def chunk_text_semantically(text: str, elements: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """
    Advanced semantic chunking using multiple strategies:
    1. Structure-aware chunking (titles, headings)
    2. Statistical semantic chunking 
    3. Fallback to intelligent rule-based chunking
    """
    if not text or not isinstance(text, str):
        return []
    
    print(f"🧩 Starting semantic chunking of {len(text):,} characters...")
    
    # Strategy 1: Structure-aware chunking using unstructured elements
    if elements:
        try:
            structured_chunks = chunk_by_structured_elements(elements)
            if structured_chunks:
                print(f"✅ Created {len(structured_chunks)} structure-based chunks")
                return structured_chunks
        except Exception as e:
            print(f"⚠️  Structure-based chunking failed: {e}")
    
    # Strategy 2: Semantic chunking using semchunk
    try:
        # Simple token counter function (approximate)
        def token_counter(text: str) -> int:
            return len(text.split())
        
        semantic_chunks = chunk(text, chunk_size=1000, token_counter=token_counter)
        if semantic_chunks:
            processed_chunks = []
            for i, chunk_text in enumerate(semantic_chunks):
                processed_chunks.append({
                    "content": chunk_text,
                    "metadata": {
                        "chunk_id": i,
                        "chunk_type": "semantic",
                        "source": "semchunk"
                    }
                })
            print(f"✅ Created {len(processed_chunks)} semantic chunks using semchunk")
            return processed_chunks
    except Exception as e:
        print(f"⚠️  Semantic chunking with semchunk failed: {e}")
    
    # Strategy 3: Intelligent rule-based chunking (enhanced fallback)
    print("🔄 Using enhanced rule-based chunking as fallback...")
    return chunk_text_intelligently(text)

def chunk_by_structured_elements(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Chunk based on document structure from unstructured elements"""
    chunks = []
    current_chunk = {"text": "", "metadata": {}, "elements": []}
    
    for element in elements:
        element_type = element.get("type", "Unknown")
        element_text = element.get("text", "").strip()
        
        if not element_text:
            continue
            
        # Start new chunk on structural boundaries
        if element_type in ["Title", "Header", "Header1", "Header2", "NarrativeText"] and len(current_chunk["text"]) > 500:
            if current_chunk["text"].strip():
                chunks.append({
                    "content": current_chunk["text"].strip(),
                    "chunk_id": len(chunks),
                    "method": "structure_aware",
                    "token_count": len(current_chunk["text"].split()),
                    "char_count": len(current_chunk["text"]),
                    "element_types": list(set(e.get("type", "") for e in current_chunk["elements"])),
                    "metadata": current_chunk["metadata"]
                })
                current_chunk = {"text": "", "metadata": {}, "elements": []}
        
        # Add element to current chunk
        current_chunk["text"] += f" {element_text}"
        current_chunk["elements"].append(element)
        
        # Update metadata with page info if available
        if "metadata" in element and element["metadata"].get("page_number"):
            page_num = element["metadata"]["page_number"]
            if "page_range" not in current_chunk["metadata"]:
                current_chunk["metadata"]["page_range"] = [page_num, page_num]
            else:
                current_chunk["metadata"]["page_range"][1] = page_num
    
    # Add final chunk
    if current_chunk["text"].strip():
        chunks.append({
            "content": current_chunk["text"].strip(),
            "chunk_id": len(chunks),
            "method": "structure_aware",
            "token_count": len(current_chunk["text"].split()),
            "char_count": len(current_chunk["text"]),
            "element_types": list(set(e.get("type", "") for e in current_chunk["elements"])),
            "metadata": current_chunk["metadata"]
        })
    
    return chunks

def chunk_text_intelligently(text: str) -> List[Dict[str, Any]]:
    """Enhanced rule-based chunking with topic boundary detection"""
    if not text:
        return []
    
    # Use NLTK for sentence detection if available
    try:
        sentences = nltk.sent_tokenize(text)
    except:
        # Fallback sentence splitting
        sentences = re.split(r'[.!?]+\s+', text)
    
    chunks = []
    current_chunk = ""
    sentence_count = 0
    
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
            
        # Check if adding this sentence would exceed limits
        potential_chunk = f"{current_chunk} {sentence}".strip()
        
        # Chunk boundaries based on multiple criteria
        should_split = (
            len(potential_chunk) > 1200 or  # Character limit
            sentence_count > 8 or  # Sentence limit
            (len(current_chunk) > 400 and is_topic_boundary(sentence))  # Topic boundary
        )
        
        if should_split and current_chunk:
            chunks.append({
                "content": current_chunk.strip(),
                "chunk_id": len(chunks),
                "method": "intelligent_rule_based",
                "token_count": len(current_chunk.split()),
                "char_count": len(current_chunk),
                "sentence_count": sentence_count
            })
            current_chunk = sentence
            sentence_count = 1
        else:
            current_chunk = potential_chunk
            sentence_count += 1
    
    # Add final chunk
    if current_chunk.strip():
        chunks.append({
            "content": current_chunk.strip(),
            "chunk_id": len(chunks),
            "method": "intelligent_rule_based",
            "token_count": len(current_chunk.split()),
            "char_count": len(current_chunk),
            "sentence_count": sentence_count
        })
    
    return chunks

def is_topic_boundary(sentence: str) -> bool:
    """Detect potential topic boundaries using linguistic cues"""
    sentence_lower = sentence.lower()
    
    # Topic transition indicators
    transition_patterns = [
        r'\b(next|now|furthermore|moreover|additionally|however|nevertheless|meanwhile|subsequently)\b',
        r'\b(chapter|section|part|step)\s+\d+',
        r'\b(first|second|third|finally|lastly|in conclusion)\b',
        r'\b(another|different|alternative|opposite)\b',
        r'\b(moving on|turning to|shifting to)\b'
    ]
    
    for pattern in transition_patterns:
        if re.search(pattern, sentence_lower):
            return True
    
    return False

# Legacy function removed as requested

# === CONTENT VALIDATION AND SANITIZATION FUNCTIONS ===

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
    if not content or not isinstance(content, str):
        return f"## {expected_title}\n\nContent could not be generated."
    
    content = content.strip()
    
    # Ensure the content starts with the correct title
    if not content.startswith(f"## {expected_title}"):
        # Remove any existing headers and add the correct one
        content = re.sub(r'^#+\s*[^\n]*\n*', '', content, flags=re.MULTILINE)
        content = f"## {expected_title}\n\n{content.strip()}"
    
    # Ensure content has substantial text beyond just the title
    content_without_title = re.sub(r'^##\s*[^\n]*\n*', '', content, flags=re.MULTILINE)
    if not content_without_title.strip() or len(content_without_title.strip()) < 50:
        return f"## {expected_title}\n\nContent for this topic could not be generated from the available materials. Please refer to the original course materials for more information."
    
    # Limit total content length to prevent UI issues
    if len(content) > 10000:  # 10KB limit
        content = content[:9900] + "...\n\n[Content truncated for display]"
    
    # Sanitize potential markdown injection
    content = re.sub(r'```[^`]*```', '[Code block removed]', content)  # Remove code blocks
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

def validate_and_clean_flashcards(flashcards_data: List[Dict], used_terms: set) -> List[Dict]:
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

async def extract_structured_content_from_pdf(file: UploadFile) -> Dict[str, Any]:
    """Extract structured content from PDF using unstructured library"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="File is not a PDF")

    max_file_size = 50 * 1024 * 1024  # 50MB per file
    safe_filename = re.sub(r'[^a-zA-Z0-9._-]', '_', file.filename)
    
    pdf_bytes = await file.read()
    
    if len(pdf_bytes) > max_file_size:
        print(f"⚠️  File {safe_filename} too large, skipping")
        return {
            "text": f"[File {safe_filename} too large to process]",
            "elements": [],
            "metadata": {"filename": safe_filename, "method": "skipped", "reason": "too_large"}
        }

    def sync_extract_structured(pdf_bytes):
        print(f"🔍 Extracting structured content from {safe_filename} using unstructured...")
        
        # Save bytes to temporary file for unstructured
        import tempfile
        import os
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp_file:
            tmp_file.write(pdf_bytes)
            tmp_path = tmp_file.name
        
        try:
            # Use unstructured to partition PDF with fast processing for local development
            elements = partition_pdf(
                filename=tmp_path,
                strategy="auto",  # Fast processing for local development
                infer_table_structure=False,  # Skip table inference for speed
                extract_images_in_pdf=False,  # Skip images for text-focused processing
                chunking_strategy=None  # No chunking for speed
            )
            
            # Process elements to extract text and metadata
            structured_content = []
            full_text = []
            
            for element in elements:
                element_data = {
                    "text": str(element),
                    "type": getattr(element, 'category', type(element).__name__),
                    "metadata": {}
                }
                
                # Extract metadata if available
                if hasattr(element, 'metadata'):
                    element_data["metadata"] = {
                        "page_number": getattr(element.metadata, 'page_number', None),
                        "coordinates": getattr(element.metadata, 'coordinates', None),
                        "parent_id": getattr(element.metadata, 'parent_id', None),
                        "filename": safe_filename
                    }
                
                structured_content.append(element_data)
                
                # Add to full text if it has meaningful content
                if element_data["text"].strip():
                    full_text.append(element_data["text"])
            
            # Clean up temp file
            os.unlink(tmp_path)
            
            combined_text = "\n\n".join(full_text)
            combined_text = ' '.join(combined_text.split())  # Normalize whitespace
            
            print(f"✅ Extracted {len(structured_content)} elements from {safe_filename}")
            
            return {
                "text": f"\n\n--- START OF DOCUMENT: {safe_filename} ---\n\n{combined_text}\n\n--- END OF DOCUMENT: {safe_filename} ---\n\n",
                "elements": structured_content,
                "metadata": {
                    "filename": safe_filename,
                    "method": "unstructured",
                    "element_count": len(structured_content),
                    "total_chars": len(combined_text)
                }
            }
            
        except Exception as unstructured_error:
            print(f"❌ Unstructured failed for {safe_filename}: {unstructured_error}")
            # Clean up temp file if it exists
            if 'tmp_path' in locals() and os.path.exists(tmp_path):
                os.unlink(tmp_path)
            return {
                "text": f"[Error extracting text from {safe_filename}: {str(unstructured_error)}]",
                "elements": [],
                "metadata": {"filename": safe_filename, "method": "failed", "error": str(unstructured_error)}
            }

    
    try:
        return await asyncio.to_thread(sync_extract_structured, pdf_bytes)
    except Exception as e:
        print(f"❌ Error processing {safe_filename}: {str(e)}")
        return {
            "text": f"[Error extracting text from {safe_filename}: {str(e)}]",
            "elements": [],
            "metadata": {"filename": safe_filename, "method": "failed", "error": str(e)}
        }


# Extract text from uploaded PDF files with security validation
async def extract_text_from_pdfs(files: List[UploadFile]) -> Tuple[str, List[Dict[str, Any]]]:
    """Extract text from uploaded PDF files concurrently with security validation"""
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    
    max_files = 20  # Security limit
    
    if len(files) > max_files:
        raise HTTPException(status_code=400, detail=f"Too many files (max {max_files})")
    
    # Create co-routine for each file
    tasks = [extract_structured_content_from_pdf(file) for file in files]

    # Wait for all tasks to complete
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Combine results, filter out errors
    combined_text = ""
    all_elements = []
    
    for result in results:
        if isinstance(result, Exception):
            print(f"⚠️  Skipping file due to error: {str(result)}")
            continue
        if isinstance(result, dict):
            combined_text += result["text"]
            all_elements.extend(result["elements"])

    return combined_text, all_elements

# Generate course structure from relevant chunks with validation
async def generate_structure_from_chunks(structural_chunks: List[str]) -> Dict[str, Any]:
    """Generate course structure from relevant chunks with validation and comprehensive logging"""
    if not structural_chunks: # If there are no structural chunks, return an empty course
        logging.warning("⚠️  No structural chunks provided for structure generation")
        return {
            "course_title": "Generated Course",
            "sections": []
        }
    
    # Combine and limit structural text
    combined_structural_text = ' '.join(structural_chunks)[:30000]
    
    print(f"📋 Full document text: {len(combined_structural_text):,} characters - feeding to structure generation")
    logging.info(f"📋 Structure generation input: {len(combined_structural_text):,} characters from {len(structural_chunks)} chunks")
    
    # Enhanced structure generation prompt with tiered fallback strategy
    structure_model = MODEL_CONFIG["structure_generation"]  # gemini-2.5-pro
    fallback_models = [
        MODEL_CONFIG["structure_fallback_1"],  # claude-4-sonnet-20250514
        MODEL_CONFIG["structure_fallback_2"],  # gpt-4o
    ]
    
    # The enhanced prompt for comprehensive course structure
    structure_prompt = f"""
    You are a WORLD-CLASS INSTRUCTIONAL DESIGNER with expertise from Khan Academy, Coursera, and MIT OpenCourseWare. Your mission is to create a course structure that SURPASSES the best educational platforms.
    
    You will design a comprehensive, research-backed course blueprint that rivals the top 1% of educational content worldwide. This blueprint will guide AI models to create content that is more engaging, pedagogically advanced, and effective than traditional textbooks.

    PEDAGOGICAL EXCELLENCE FRAMEWORK:
    
    1. MASTERY-BASED LEARNING (Khan Academy Approach):
       - Design prerequisite chains where concepts build systematically
       - Create granular learning objectives that can be individually mastered
       - Structure content for personalized pacing and gap identification
    
    2. SEGMENTED COGNITIVE LOAD (Research-Backed):
       - Break complex topics into digestible micro-lessons
       - Design natural stopping points to prevent cognitive overload
       - Create scaffolded difficulty progression within each subsection
    
    3. ACTIVE LEARNING INTEGRATION:
       - Prioritize interactive content types over passive reading
       - Design frequent knowledge checks and application opportunities
       - Include real-world case studies and worked examples
    
    4. MULTI-MODAL ENGAGEMENT:
       - Specify diverse content formats (visual, textual, interactive)
       - Design complementary assessment types (conceptual, procedural, application)
       - Include multimedia enhancement suggestions
    
    ADVANCED CONTENT TYPE TAXONOMY:
    Choose the MOST EFFECTIVE content type for each subsection:
    - "Conceptual Introduction": First-principles explanation with analogies
    - "Worked Example": Step-by-step problem solving with reasoning
    - "Interactive Simulation": Guided exploration of dynamic concepts
    - "Case Study Analysis": Real-world application with critical thinking
    - "Comparative Analysis": Side-by-side examination of related concepts
    - "Historical Context": Evolution and development of ideas
    - "Practical Workshop": Hands-on application and skill building
    - "Synthesis Integration": Connecting multiple concepts together
    
    ANALYSIS APPROACH:
    1. Identify major themes and perform prerequisite dependency analysis
    2. Group related topics into coherent, mastery-based learning sequences
    3. For each subsection, perform ADVANCED pedagogical analysis:
        a. Create specific, measurable learning objective with success criteria
        b. Design engaging transitional hook with narrative flow
        c. Extract optimal keywords for semantic retrieval
        d. Formulate thought-provoking questions that drive deep understanding
        e. Select the most pedagogically effective content type from taxonomy
        f. Design multi-modal enhancements (visual, interactive, analogical)
        g. Create assessment prompts targeting different cognitive levels

    Return JSON with this EXACT format. Pay close attention to the detailed subsection object:
    {{
    "course_title": "Clear, descriptive title that captures the essence of the course",
    "sections": [
        {{
        "section_title": "Section 1: Foundational Concepts in [Topic]",
        "section_goal": "A brief statement describing the overall learning objective for this section.",
        "subsections": [
            {{
            "subsection_title": "Understanding [Specific Concept]",
            "guideline": "A concise, one-sentence directive for the content of THIS subsection.",
            "transitional_hook": "A short, narrative sentence that links this subsection to the previous one.",
            "key_terms_for_retrieval": ["list", "of", "the most critical keywords", "and jargon for RAG"],
            "critical_questions_to_answer": ["list", "of 2-3 essential questions", "the final content must address"],
            "suggested_content_type": "string (Choose from the Advanced Content Type Taxonomy above)",
            "enhancement_suggestions": [
                {{
                "type": "string ('Interactive Diagram', 'Real-World Example', 'Step-by-Step Visual', 'Conceptual Animation', 'Comparative Chart', 'Hands-On Exercise', 'Memory Device', or 'Analogy')",
                "description": "string (Specific, actionable suggestion that enhances understanding)"
                }}
            ],
            "assessment_prompts": ["list", "of 2-3 specific prompts", "for generating quiz questions"]
            }}
        ]
        }}
    ]
    }}

    WORLD-CLASS REQUIREMENTS:
    - Create 4-6 masterfully organized sections, each with 3-6 micro-learning subsections that build mastery systematically
    - Every subsection must be independently learnable but contribute to overall course coherence
    - ALL fields in the JSON object are mandatory and must exceed industry standards
    
    SPECIFIC FIELD REQUIREMENTS:
    - `guideline`: Write measurable learning objectives with clear success criteria (avoid vague terms like "understand")
    - `transitional_hook`: Create compelling narrative bridges that maintain engagement and show conceptual connections
    - `key_terms_for_retrieval`: Include domain-specific terminology, synonyms, and related concepts for optimal vector search
    - `critical_questions_to_answer`: Design thought-provoking questions that drive deep understanding, not just recall
    - `suggested_content_type`: MUST select from the Advanced Content Type Taxonomy based on pedagogical effectiveness
    - `enhancement_suggestions`: Provide 2-3 innovative, multi-modal enhancements that leverage different learning modalities
    - `assessment_prompts`: Create diverse prompts spanning Bloom's Taxonomy levels (Application, Analysis, Synthesis, Evaluation)
    
    EXCELLENCE STANDARDS:
    - Each subsection should be completable in 5-15 minutes (optimal attention span)
    - Content types should vary across subsections to maintain engagement
    - Assessment prompts should test different cognitive skills (conceptual, procedural, application)
    - Enhancement suggestions should appeal to visual, auditory, and kinesthetic learners

    CONTENT TO ANALYZE:
    {combined_structural_text}

    Now, create your comprehensive course blueprint.
    """
    
    # Generate structure using tiered fallback approach with comprehensive logging
    structure = None
    models_to_try = [structure_model] + fallback_models
    
    for i, model in enumerate(models_to_try):
        try:
            model_type = "primary" if i == 0 else f"fallback #{i}"
            print(f"🤖 Attempting structure generation with {model} ({model_type})...")
            logging.info(f"🤖 Starting structure generation with {model} ({model_type})")
            
            # Use much longer timeout for enhanced structure generation (complex prompts need more time)  
            timeout = 180.0 if i == 0 else 120.0
            
            structure_json = await asyncio.wait_for(
                call_llm_async_with_retry(model, structure_prompt, "json_object", max_retries=2),
                timeout=timeout
            )
            
            if not structure_json or structure_json.strip() == '':
                print(f"❌ {model} returned empty response")
                logging.error(f"❌ {model} returned empty response")
                continue  # Try next model
            
            # Strip markdown code blocks if present
            cleaned_json = structure_json.strip()
            if cleaned_json.startswith('```json'):
                cleaned_json = cleaned_json[7:]  # Remove ```json
            if cleaned_json.startswith('```'):
                cleaned_json = cleaned_json[3:]  # Remove ```
            if cleaned_json.endswith('```'):
                cleaned_json = cleaned_json[:-3]  # Remove trailing ```
            
            cleaned_json = cleaned_json.strip()
            
            try:
                structure = json.loads(cleaned_json)
            except json.JSONDecodeError as json_error:
                print(f"❌ {model} returned invalid JSON after cleaning: {json_error}")
                logging.error(f"❌ {model} returned invalid JSON after cleaning: {json_error}")
                print(f"🔍 Raw response: {repr(structure_json[:500])}")
                print(f"🔍 Cleaned response: {repr(cleaned_json[:500])}")
                continue  # Try next model
            print(f"✅ Structure generation successful with {model}")
            logging.info(f"✅ Structure generation successful with {model}")
            break  # Success, exit the loop
            
        except Exception as e:
            print(f"❌ Structure generation failed with {model}: {e}")
            logging.error(f"❌ Structure generation failed with {model}: {e}")
            
            if i == len(models_to_try) - 1:  # Last model failed
                print("❌ All structure generation models failed")
                logging.error("❌ All structure generation models failed")
                
                # Final fallback: basic structure
                structure = {
                    "course_title": "Generated Course",
                    "sections": []
                }
                logging.warning("⚠️  Using fallback empty structure")
            else:
                print(f"🔄 Trying next fallback model...")
                continue
    
    # Validate and sanitize structure
    if not isinstance(structure, dict):
        logging.error("❌ Invalid structure format after generation")
        raise ValueError("Invalid structure format")
    
    # Ensure required fields exist
    if "course_title" not in structure:
        structure["course_title"] = "Generated Course"
        logging.warning("⚠️  Added missing course_title")
    
    # Ensure sections exist and are valid
    if "sections" not in structure or not isinstance(structure["sections"], list):
        structure["sections"] = []
        logging.warning("⚠️  Added missing or invalid sections array")
    
    # Limit and validate sections
    original_section_count = len(structure["sections"])
    structure["sections"] = structure["sections"][:6]  # Max 6 sections
    if len(structure["sections"]) < original_section_count:
        logging.info(f"📊 Limited sections from {original_section_count} to {len(structure['sections'])}")
    
    # Validate and sanitize sections
    for section in structure["sections"]:
        if not isinstance(section, dict):
            continue
        
        # Handle section title normalization while preserving rich metadata
        section_title_field = "section_title" if "section_title" in section else "title"
        if section_title_field not in section or not isinstance(section[section_title_field], str):
            section["title"] = "Untitled Section"
            logging.warning("⚠️  Fixed missing section title")
        else:
            original_title = section[section_title_field]
            section["title"] = sanitize_title(section[section_title_field])
            if section["title"] != original_title:
                logging.info(f"📝 Sanitized section title: '{original_title}' → '{section['title']}'")
            # Keep both field names for compatibility
            if section_title_field == "section_title":
                section["section_title"] = section["title"]
        
        # Preserve section-level metadata for frontend delivery
        try:
            section_metadata_fields = ["section_goal"]
            section_metadata = {}
            for field in section_metadata_fields:
                if field in section and section[field] is not None:
                    try:
                        # Validate metadata field is serializable
                        json.dumps(section[field])
                        section_metadata[field] = section[field]
                        logging.info(f"✅ Preserved section metadata '{field}' for '{section.get('title', 'Unknown')}'")
                    except (TypeError, ValueError) as e:
                        logging.warning(f"⚠️  Skipped non-serializable section metadata '{field}': {e}")
                        continue
            
            # Add section metadata if any exists
            if section_metadata:
                section["metadata"] = section_metadata
                logging.info(f"📋 Preserved {len(section_metadata)} section metadata fields")
        except Exception as e:
            logging.error(f"❌ Error preserving section metadata: {e}")
            # Continue without section metadata rather than failing
        
        # Validate subsections while preserving all rich metadata
        if "subsections" in section:
            for subsection in section["subsections"]:
                if not isinstance(subsection, dict):
                    continue
                
                # Handle subsection title normalization
                subsection_title_field = "subsection_title" if "subsection_title" in subsection else "title"
                if subsection_title_field not in subsection or not isinstance(subsection[subsection_title_field], str):
                    subsection["title"] = "Untitled Subsection"
                    logging.warning("⚠️  Fixed missing subsection title")
                else:
                    original_title = subsection[subsection_title_field]
                    subsection["title"] = sanitize_title(subsection[subsection_title_field])
                    if subsection["title"] != original_title:
                        logging.info(f"📝 Sanitized subsection title: '{original_title}' → '{subsection['title']}'")
                    # Keep both field names for compatibility
                    if subsection_title_field == "subsection_title":
                        subsection["subsection_title"] = subsection["title"]
                
                # Handle guidelines normalization
                guideline_field = "guideline" if "guideline" in subsection else "guidelines"
                if guideline_field not in subsection or not isinstance(subsection[guideline_field], str):
                    subsection["guidelines"] = "No guidelines available"
                    logging.warning("⚠️  Added missing subsection guidelines")
                else:
                    subsection["guidelines"] = subsection[guideline_field]
                    # Keep both field names for compatibility
                    if guideline_field == "guideline":
                        subsection["guideline"] = subsection["guidelines"]
                
                # Preserve all rich metadata fields from architect
                rich_fields = [
                    "transitional_hook", "key_terms_for_retrieval", 
                    "critical_questions_to_answer", "suggested_content_type",
                    "enhancement_suggestions", "assessment_prompts"
                ]
                for field in rich_fields:
                    if field not in subsection:
                        if field == "transitional_hook":
                            subsection[field] = "Begin this lesson by building upon previous concepts."
                        elif field == "key_terms_for_retrieval":
                            subsection[field] = [subsection["title"].replace(" ", "_").lower()]
                        elif field == "critical_questions_to_answer":
                            subsection[field] = ["What are the key concepts in this topic?", "How does this relate to the broader subject?"]
                        elif field == "suggested_content_type":
                            subsection[field] = "Explanatory Text"
                        elif field == "enhancement_suggestions":
                            subsection[field] = [{"type": "Visual Aid", "description": "Clear examples to illustrate concepts"}]
                        elif field == "assessment_prompts":
                            subsection[field] = ["Generate questions that test understanding of key concepts", "Create flashcards for important terminology"]
                        logging.warning(f"⚠️  Added missing rich field '{field}' to subsection '{subsection['title']}'")
                    else:
                        logging.info(f"✅ Preserved rich field '{field}' in subsection '{subsection['title']}'")
                
    
    total_sections = len(structure["sections"])
    total_subsections = sum(len(s.get("subsections", [])) for s in structure["sections"])
    
    logging.info(f"📋 Final structure validation:")
    logging.info(f"  Course: {structure['course_title']}")
    logging.info(f"  Sections: {total_sections}")
    logging.info(f"  Subsections: {total_subsections}")
    
    return structure

# === PROGRESS BAR SUPPORT (SSE) ===
progress_states = {}
progress_lock = threading.Lock()
PROGRESS_TTL = 600  # seconds (10 min)

def set_progress(progress_id: str, percent: int, phase: str, error: Optional[str] = None):
    with progress_lock:
        progress_states[progress_id] = {
            "percent": max(0, min(100, percent)),
            "phase": phase,
            "error": error,
            "timestamp": time.time()
        }

def get_progress(progress_id: str):
    with progress_lock:
        return progress_states.get(progress_id)

def cleanup_progress(progress_id: str):
    with progress_lock:
        if progress_id in progress_states:
            del progress_states[progress_id]

def cleanup_expired_progress():
    now = time.time()
    with progress_lock:
        expired = [pid for pid, v in progress_states.items() if now - v.get("timestamp", 0) > PROGRESS_TTL]
        for pid in expired:
            del progress_states[pid]

@app.get("/api/generate-course/progress/{progress_id}")
async def course_progress_sse(progress_id: str, request: Request):
    """SSE endpoint for course generation progress"""
    if not progress_id or not isinstance(progress_id, str):
        async def error_stream():
            yield f"event: error\ndata: {{\"error\": \"Invalid progress_id\"}}\n\n"
        return StreamingResponse(error_stream(), media_type="text/event-stream")
    
    async def event_stream():
        # Wait for progress to be initialized (up to 10 seconds)
        wait_time = 0
        max_wait = 10
        
        while wait_time < max_wait:
            cleanup_expired_progress()
            progress = get_progress(progress_id)
            if progress is not None:
                break
            await asyncio.sleep(0.5)
            wait_time += 0.5
        
        if progress is None:
            yield f"event: error\ndata: {{\"error\": \"Progress not found after waiting\"}}\n\n"
            return
        
        # Send initial progress
        data = {k: v for k, v in progress.items() if k != "timestamp"}
        yield f"data: {json.dumps(data)}\n\n"
        last_sent = progress.copy()
        
        # Continue streaming updates
        while True:
            if await request.is_disconnected():
                break
                
            await asyncio.sleep(0.5)
            cleanup_expired_progress()
            current_progress = get_progress(progress_id)
            
            if current_progress is None:
                yield f"event: error\ndata: {{\"error\": \"Progress expired\"}}\n\n"
                break
            
            if current_progress != last_sent:
                data = {k: v for k, v in current_progress.items() if k != "timestamp"}
                yield f"data: {json.dumps(data)}\n\n"
                last_sent = current_progress.copy()
            
            if current_progress.get("percent", 0) >= 100 or current_progress.get("error"):
                # Clean up after done/error
                cleanup_progress(progress_id)
                break
    
    return StreamingResponse(
        event_stream(), 
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Cache-Control"
        }
    )

@app.post("/api/generate-course/init-progress")
async def init_progress():
    """Initialize progress tracking and return progress_id"""
    progress_id = f"progress_{uuid.uuid4().hex[:8]}"
    set_progress(progress_id, 0, "Initializing course generation...")
    return {"progress_id": progress_id}

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": time.time()}

@app.get("/api/test-llm")
async def test_llm():
    """Test endpoint to verify LLM providers are working"""
    try:
        # Test OpenAI
        openai_result = None
        try:
            openai_result, _ = call_llm_sync("gpt-4o-mini", "Say 'OpenAI is working'", "text")
        except Exception as e:
            openai_result = f"OpenAI error: {str(e)}"
        
        # Test Anthropic
        anthropic_result = None
        try:
            anthropic_result, _ = call_llm_sync("claude-4-opus-20250514", "Say 'Anthropic is working'", "text")
        except Exception as e:
            anthropic_result = f"Anthropic error: {str(e)}"
        
        return {
            "openai_test": openai_result,
            "anthropic_test": anthropic_result,
            "timestamp": time.time()
        }
    except Exception as e:
        return {"error": str(e), "timestamp": time.time()}

# API endpoint - generate a course
@app.post("/api/generate-course")
async def generate_course(
    files: list[UploadFile] = File(..., alias="files"),
    progress_id: str = Form("")
):
    start_time = time.time() # Start time
    course_id = f"course_{int(time.time())}_{uuid.uuid4().hex[:8]}"  # Unique course ID
    vector_db = None # Vector database
    
    # Log the start of course generation
    logging.info("=" * 100)
    logging.info("🚀 STARTING COURSE GENERATION")
    logging.info(f"Course ID: {course_id}")
    logging.info(f"Files: {[f.filename for f in files]}")
    logging.info(f"Progress ID: {progress_id}")
    logging.info("=" * 100)
    
    # Defensive: progress_id may be None or invalid
    if not progress_id or not isinstance(progress_id, str) or progress_id == "":
        progress_id = f"progress_{uuid.uuid4().hex[:8]}"
    progress_id = str(progress_id)
    set_progress(progress_id, 0, "Starting course generation")
    
    print(f"\n=== STARTING COURSE GENERATION (Vector DB) ===")
    print(f"Course ID: {course_id}")
    
    try:
        if not files: # If no files are uploaded, raise an error
            set_progress(progress_id, 100, "Error: No files uploaded.", error="No files uploaded.")
            raise HTTPException(status_code=400, detail="No files uploaded.")

        # === PHASE 1: DOCUMENT PROCESSING ===
        set_progress(progress_id, 5, "Extracting text from PDFs")
        print(f"\n📄 PHASE 1: Document Processing") # Print the phase
        
        # Extract text from PDFs
        combined_text, all_elements = await extract_text_from_pdfs(files)
        set_progress(progress_id, 10, f"Extracted {len(combined_text):,} chars from PDFs")
        print(f"📊 Total extracted text: {len(combined_text):,} characters")
        
        if not combined_text.strip(): # If the combined text is empty, raise an error
            set_progress(progress_id, 100, "Error: No text extracted.", error="Could not extract text from the uploaded PDF(s).")
            raise HTTPException(status_code=400, detail="Could not extract text from the uploaded PDF(s).")
        
        # Create semantic chunks for vector DB
        chunks = chunk_text_semantically(combined_text, all_elements)
        set_progress(progress_id, 15, f"Created {len(chunks)} semantic chunks")
        print(f"📄 Created {len(chunks)} semantic chunks using advanced chunking strategies")
        
        if not chunks: # If no chunks are created, raise an error
            set_progress(progress_id, 100, "Error: No valid content chunks.", error="No valid content chunks created.")
            raise HTTPException(status_code=400, detail="No valid content chunks created.")
        
        # === PHASE 2: VECTOR DATABASE SETUP ===
        set_progress(progress_id, 20, "Setting up vector database")
        print(f"\n🗄️ PHASE 2: Vector Database Setup")
        
        vector_db = CourseVectorDB(course_id) # Create a vector database
        
        # Extract content and prepare metadata for vector storage
        chunk_texts = [chunk["content"] for chunk in chunks]
        chunk_metadata = [
            {
                "chunk_id": i, 
                "char_count": len(chunk["content"]), 
                "course_id": course_id,
                "chunk_type": chunk.get("metadata", {}).get("chunk_type", "unknown"),
                "source": chunk.get("metadata", {}).get("source", "unknown")
            }
            for i, chunk in enumerate(chunks)
        ]
        vector_db.store_chunks(chunk_texts, chunk_metadata) # Store the chunks in the vector database    
        set_progress(progress_id, 30, "Stored chunks in vector DB")
        
        # === PHASE 3: STRUCTURE EXTRACTION ===
        set_progress(progress_id, 40, "Extracting course structure")
        print(f"\n🔍 PHASE 3: Structure Extraction") # Print the phase
        print(f"📋 Document size: {len(chunks)} chunks (~{sum(len(chunk) for chunk in chunks):,} chars)")
        
        # Use Gemini 2.5 Pro's large context window to process the full document
        print(f"📋 Using full document with {len(chunks)} semantic chunks for Gemini 2.5 Pro analysis")
        
        # Extract content from semantic chunks
        chunk_contents = [chunk["content"] if isinstance(chunk, dict) else chunk for chunk in chunks]
        
        print(f"📋 Using generate_structure_from_chunks function with {len(chunk_contents)} chunks")
        
        # Use the dedicated structure generation function
        structure = await generate_structure_from_chunks(chunk_contents)
        
        total_sections = len(structure["sections"]) # Total sections
        total_subsections = sum(len(s["subsections"]) for s in structure["sections"]) # Total subsections
        
        print(f"📋 Structure extracted:") # Print the structure
        print(f"    Course: {structure['course_title']}") # Print the course title
        print(f"    Sections: {total_sections}") # Print the total sections
        print(f"    Subsections: {total_subsections}") # Print the total subsections
        
        if total_subsections == 0: # If there are no subsections, raise an error
            set_progress(progress_id, 100, "Error: No course structure.", error="No course structure could be extracted from the documents.")
            raise HTTPException(status_code=400, detail="No course structure could be extracted from the documents.")
        
        # === PHASE 4: CONTENT GENERATION ===
        set_progress(progress_id, 60, "Generating lesson content")
        print(f"\n📝 PHASE 4: Content Generation (Vector-Enhanced)") # Print the phase

        import re
        BATCH_SIZE = 1  # Reduced to 1 for faster, more reliable calls
        content_semaphore = asyncio.Semaphore(2)  # Reduced concurrency to avoid rate limits

        # Calculate total batches for accurate progress tracking
        total_subsections = sum(len(s["subsections"]) for s in structure["sections"])
        total_batches = sum(math.ceil(len(s["subsections"]) / BATCH_SIZE) for s in structure["sections"])
        completed_batches = 0
        
        logging.info(f"📊 Content Generation Setup:")
        logging.info(f"  Total subsections: {total_subsections}")
        logging.info(f"  Total batches: {total_batches}")
        logging.info(f"  Batch size: {BATCH_SIZE}")
        logging.info(f"  Concurrency limit: {content_semaphore._value}")
        
        print(f"📊 Will process {total_subsections} subsections in {total_batches} batches")

        async def generate_subsection_content_batch(section, batch, section_idx, batch_start):
            nonlocal completed_batches
            batch_id = f"{section_idx+1}.{batch_start+1}"
            
            logging.info(f"🔄 Starting batch {batch_id}: {batch[0]['title']}")
            
            async with content_semaphore:
                try:
                    logging.info(f"✅ Acquired semaphore for batch {batch_id}")
                    print(f"  🔍 [{section_idx+1}] Generating content for subsection: {batch[0]['title']}")
                    
                    subsection = batch[0]  # Since BATCH_SIZE = 1
                    
                    # OPTIMIZED: Use architect's expert key terms for enhanced retrieval
                    base_query = f"{section.get('section_title', section.get('title', ''))} {subsection.get('subsection_title', subsection.get('title', ''))}"
                    
                    # Get architect's expert-crafted key terms
                    key_terms = subsection.get('key_terms_for_retrieval', [])
                    key_terms_str = ' '.join(key_terms) if key_terms else ''
                    
                    # Enhanced query using architect's expertise
                    enhanced_query = f"{base_query} {key_terms_str}".strip()
                    
                    # Content-type aware retrieval count
                    content_type = subsection.get('suggested_content_type', 'Explanatory Text')
                    if content_type in ['Worked Example', 'Case Study']:
                        top_k = 7  # More context needed for examples
                    elif content_type in ['Definition', 'Summary']:
                        top_k = 3  # Less context needed for definitions
                    else:
                        top_k = 5  # Default for explanatory text
                    
                    print(f"    🔍 Enhanced query: '{enhanced_query}' (content type: {content_type}, top_k: {top_k})")
                    logging.info(f"📄 Batch {batch_id} enhanced query: '{enhanced_query}' with {len(key_terms)} expert key terms")
                    
                    relevant_chunks = vector_db.query_relevant_chunks(enhanced_query, top_k=top_k)
                    
                    batch_context = ""
                    if relevant_chunks:
                        # Content-type aware context length optimization
                        if content_type in ['Worked Example', 'Case Study']:
                            max_context = 10000  # More context needed for examples/cases
                        elif content_type in ['Definition', 'Summary']:
                            max_context = 4000   # Less context needed for definitions
                        else:
                            max_context = 7000   # Default for explanatory text
                        
                        # Combine multiple chunks with optimized context length
                        batch_context = ' '.join(relevant_chunks)[:max_context]
                        print(f"    ✅ Found context: {len(batch_context):,} characters (optimized for {content_type})")
                        print(f"    📄 Context preview: {batch_context[:300]}...")
                        print(f"    🎯 Used {len(key_terms)} expert key terms: {key_terms}")
                        logging.info(f"📄 Batch {batch_id} enhanced context: {len(batch_context)} chars using {len(key_terms)} key terms")
                    else:
                        print(f"    ⚠️  No relevant context found for enhanced query: '{enhanced_query}'")
                        logging.warning(f"⚠️  Batch {batch_id}: No relevant context found for enhanced query")
                    
                    # Enhanced pedagogical prompt for content generation
                    # Using different models based on task complexity
                    model_for_content = MODEL_CONFIG["content_generation"]  # Using better model for main content
                    
                    # This prompt assumes you have the full `subsection_object` from the Architect
                    # and the `section_title` from its parent. `batch_context` is the RAG result.

                    combined_prompt = f"""
                    You are a WORLD-CLASS EDUCATIONAL CONTENT WRITER, comparable to the best content creators at Khan Academy, Coursera, and MIT OpenCourseWare.
                    
                    Your mission is to transform the architectural blueprint into content that SURPASSES traditional textbooks and online courses. You will create lessons that are more engaging, clearer, and pedagogically advanced than anything students have encountered before.
                    
                    CONTENT EXCELLENCE STANDARDS:
                    
                    1. COGNITIVE ENGAGEMENT:
                       - Open with compelling hooks that create curiosity and connection
                       - Use narrative flow to maintain attention throughout the lesson
                       - Include frequent "aha moments" and conceptual breakthroughs
                       - End with satisfying synthesis that shows the bigger picture
                    
                    2. CLARITY AND PRECISION:
                       - Explain complex concepts using the "Build-Up Method" (simple → complex)
                       - Use precise language with carefully chosen analogies
                       - Provide multiple explanations for difficult concepts
                       - Include explicit connections between new and prior knowledge
                    
                    3. ACTIVE LEARNING INTEGRATION:
                       - Include thought-provoking questions throughout the content
                       - Design mini-challenges and reflection points
                       - Create opportunities for students to apply concepts immediately
                       - Use interactive elements that require mental engagement
                    
                    4. MULTI-MODAL DESIGN:
                       - Structure content to support visual, auditory, and kinesthetic learners
                       - Include rich descriptions that paint mental pictures
                       - Design content that works with multimedia enhancements
                       - Create natural breakpoints for interactive elements

                    ---

                    ### ## LESSON BLUEPRINT TO EXECUTE

                    **Topic:** "{subsection.get('subsection_title', subsection.get('title', 'Unknown Topic'))}"
                    **Part of Section:** "{section.get('section_title', section.get('title', 'Unknown Section'))}"

                    **1. Engaging Opening Hook:**
                    Transform this transition idea into a compelling opening that sparks curiosity: "{subsection.get('transitional_hook', 'Begin this lesson by building upon previous concepts.')}"
                    - Make it personally relevant to students
                    - Create immediate interest and connection
                    - Set up the "need to know" for this lesson

                    **2. Measurable Learning Objective:**
                    Achieve this specific, measurable goal: "{subsection.get('guideline', subsection.get('guidelines', 'Provide comprehensive coverage of this topic.'))}"
                    - Students should be able to demonstrate mastery
                    - Include clear success criteria
                    - Connect to real-world applications

                    **3. Deep Understanding Requirements:**
                    Your content MUST enable students to confidently answer these essential questions:
                    - {chr(10).join(['- ' + q for q in subsection.get('critical_questions_to_answer', ['What are the key concepts in this topic?', 'How does this relate to the broader subject?'])])}
                    
                    Ensure each question is thoroughly addressed with examples and applications.

                    **4. Content Format and Multi-Modal Enhancements:**
                    Create content as a "{subsection.get('suggested_content_type', 'Explanatory Text')}" with these pedagogical enhancements:
                    - {chr(10).join(['- ' + item.get('type', 'Enhancement') + ': ' + item.get('description', 'General enhancement') for item in subsection.get('enhancement_suggestions', [{'type': 'Visual Aid', 'description': 'Clear examples to illustrate concepts'}])])}
                    
                    Make each enhancement meaningful and integral to understanding, not decorative.

                    **5. Assessment Design (Bloom's Taxonomy Aligned):**
                    Create assessment items that span multiple cognitive levels using these expert prompts:
                    - {chr(10).join(['- ' + prompt for prompt in subsection.get('assessment_prompts', ['Generate questions that test understanding of key concepts', 'Create flashcards for important terminology'])])}
                    
                    Balance recall, comprehension, application, and analysis questions.

                    ---

                    ### ## SOURCE MATERIAL

                    You must base your writing on the following retrieved text. Adhere strictly to this information.

                    {batch_context}

                    ---

                    ### ## OUTPUT REQUIREMENTS

                    Return your response as a single, valid JSON object matching this EXACT structure. Fulfill the "Assessment Directives" from the blueprint when creating the 'quiz' and 'flashcards' arrays.

                    {{
                    "content": "## {subsection.get('subsection_title', subsection.get('title', 'Topic'))}\n\n[Paragraph 1: Start with the 'Opening Hook' and introduce the topic.]\n\n[Paragraph 2-3: Explain the core concepts, ensuring you address all 'Content Mandates' and incorporate the 'Suggested Style and Enhancements'.]\n\n[Final Paragraph: Synthesize the key takeaways and provide a concluding thought.]",
                    "quiz": [
                        {{
                        "question": "[Question generated based on the first assessment prompt]",
                        "options": ["Plausible option 1", "Plausible option 2", "Plausible option 3", "Plausible option 4"],
                        "answer": "[Correct option]",
                        "explanations": {{
                            "[Option 1]": "[Why this is correct or incorrect based on the source material.]",
                            "[Option 2]": "[Why this is correct or incorrect based on the source material.]",
                            "[Option 3]": "[Why this is correct or incorrect based on the source material.]",
                            "[Option 4]": "[Why this is correct or incorrect based on the source material.]"
                        }}
                        }},
                        {{
                        "question": "[Question generated based on the second assessment prompt]",
                        "options": ["Plausible option 1", "Plausible option 2", "Plausible option 3", "Plausible option 4"],
                        "answer": "[Correct option]",
                        "explanations": {{
                            "[Option 1]": "[Why this is correct or incorrect based on the source material.]",
                            "[Option 2]": "[Why this is correct or incorrect based on the source material.]",
                            "[Option 3]": "[Why this is correct or incorrect based on the source material.]",
                            "[Option 4]": "[Why this is correct or incorrect based on the source material.]"
                        }}
                        }}
                    ],
                    "flashcards": [
                        {{
                        "term": "[Term generated based on an assessment prompt]",
                        "definition": "[Clear, concise definition based on the source material.]"
                        }}
                    ]
                    }}

                    **WORLD-CLASS EXECUTION STANDARDS:**
                    - Transform the architectural blueprint into content that exceeds Khan Academy and Coursera quality standards
                    - The `content` field must start with "## {subsection.get('subsection_title', subsection.get('title', 'Topic'))}" followed by two newlines
                    - Apply all four Content Excellence Standards throughout your writing
                    - Generate one quiz question for each assessment prompt (typically 2-3 questions) spanning multiple Bloom's Taxonomy levels
                    - Create flashcards that reinforce key concepts with memorable, precise definitions
                    - Ground ALL content in the provided source material while making it more accessible than the original
                    - Include natural transition points where interactive elements could be inserted
                    - Design content that works seamlessly with the specified enhancement suggestions
                    - End with a clear synthesis that connects this lesson to the broader learning journey
                    
                    **CRITICAL JSON FORMATTING:**
                    - All quotes within content must be properly escaped (use \\" not ")
                    - Newlines must be escaped as \\n
                    - Ensure all JSON strings are valid and properly terminated
                    - Double-check that your response is valid JSON before submitting
                    """
                    
                    logging.info(f"🤖 Batch {batch_id} calling LLM (prompt: {len(combined_prompt)} chars)")
                    print(f"    🔄 Calling LLM (prompt: {len(combined_prompt):,} chars)...")
                    
                    # Call LLM with combined generation
                    try:
                        combined_result = await asyncio.wait_for(
                            call_llm_async_with_retry(model_for_content, combined_prompt, response_format="json_object", max_retries=3),
                            timeout=90.0  # Extended timeout for Claude models with enhanced prompts
                        )
                        
                        logging.info(f"✅ Batch {batch_id} LLM response received: {len(combined_result)} chars")
                        print(f"    ✅ LLM response received: {len(combined_result):,} characters")
                        
                        # Clean and parse the combined result
                        try:
                            # Clean up common JSON issues from LLM responses
                            cleaned_result = combined_result.strip()
                            
                            # Remove markdown code blocks if present
                            if cleaned_result.startswith('```json'):
                                cleaned_result = cleaned_result[7:]
                            if cleaned_result.startswith('```'):
                                cleaned_result = cleaned_result[3:]
                            if cleaned_result.endswith('```'):
                                cleaned_result = cleaned_result[:-3]
                            
                            cleaned_result = cleaned_result.strip()
                            
                            # Fix common quote escaping issues in JSON strings
                            # This is a basic fix - handles unescaped quotes within content
                            import re
                            
                            # Find content field and fix quotes within it
                            def fix_quotes_in_json_string(match):
                                content_value = match.group(1)
                                # Escape quotes within the content but preserve properly escaped ones
                                content_value = content_value.replace('\\"', '___ESCAPED_QUOTE___')  # Temporarily protect escaped quotes
                                content_value = content_value.replace('"', '\\"')  # Escape unescaped quotes
                                content_value = content_value.replace('___ESCAPED_QUOTE___', '\\"')  # Restore escaped quotes
                                return f'"content": "{content_value}"'
                            
                            # Apply the fix to content field
                            cleaned_result = re.sub(r'"content":\s*"(.*?)"(?=\s*,|\s*})', fix_quotes_in_json_string, cleaned_result, flags=re.DOTALL)
                            
                            parsed_result = json.loads(cleaned_result)
                            
                            # Extract content
                            if "content" in parsed_result and parsed_result["content"]:
                                content = parsed_result["content"].strip()
                                
                                # Clean and validate content
                                if content and len(content) > 50:
                                    # Debug: Log the original content before cleaning
                                    print(f"    🔍 Original content preview: {content[:200]}...")
                                    logging.info(f"🔍 Batch {batch_id} original content: {content[:200]}...")
                                    
                                    # More conservative cleaning - only remove obvious JSON artifacts
                                    # Remove escaped newlines and quotes first
                                    content = re.sub(r'\\n', '\n', content)  # Fix escaped newlines
                                    content = re.sub(r'\\"', '"', content)  # Fix escaped quotes
                                    
                                    # Only remove JSON artifacts if they're clearly not part of the content
                                    # Check if content starts with JSON-like structure and clean carefully
                                    if content.startswith('"') and content.endswith('"'):
                                        content = content[1:-1]  # Remove surrounding quotes only
                                    elif content.startswith('{') and content.endswith('}'):
                                        # This might be a JSON object, extract content field if present
                                        try:
                                            json_content = json.loads(content)
                                            if isinstance(json_content, dict) and 'content' in json_content:
                                                content = json_content['content']
                                        except:
                                            pass  # If it's not valid JSON, keep as is
                                    
                                    # Improve paragraph structure
                                    content = re.sub(r'\n{3,}', '\n\n', content)  # Normalize multiple newlines
                                    content = re.sub(r'([.!?])\s*([A-Z])', r'\1\n\n\2', content)  # Add breaks after sentences
                                    content = re.sub(r'\n\s*\n\s*\n', '\n\n', content)  # Clean up excessive spacing
                                    
                                    # Ensure content has proper structure and correct title
                                    if not content.startswith('#') and not content.startswith('##'):
                                        # Add a title if missing
                                        content = f"## {subsection['title']}\n\n{content}"
                                    else:
                                        # If it already has a header, ensure it's properly formatted
                                        # Check if the title is complete and properly formatted
                                        if content.startswith('## '):
                                            # Extract the title from the content
                                            title_match = re.match(r'^## (.+?)(?:\n|$)', content)
                                            if title_match:
                                                extracted_title = title_match.group(1).strip()
                                                # If the extracted title doesn't match the subsection title, fix it
                                                if extracted_title != subsection['title']:
                                                    print(f"    ⚠️  Title mismatch: expected '{subsection['title']}', got '{extracted_title}'")
                                                    logging.warning(f"⚠️  Batch {batch_id}: Title mismatch - expected '{subsection['title']}', got '{extracted_title}'")
                                                    # Replace the title with the correct one
                                                    content = re.sub(r'^## .+?(?:\n|$)', f"## {subsection['title']}\n", content)
                                        elif content.startswith('# '):
                                            # Handle single # headers as well
                                            title_match = re.match(r'^# (.+?)(?:\n|$)', content)
                                            if title_match:
                                                extracted_title = title_match.group(1).strip()
                                                if extracted_title != subsection['title']:
                                                    print(f"    ⚠️  Title mismatch: expected '{subsection['title']}', got '{extracted_title}'")
                                                    logging.warning(f"⚠️  Batch {batch_id}: Title mismatch - expected '{subsection['title']}', got '{extracted_title}'")
                                                    # Replace the title with the correct one
                                                    content = re.sub(r'^# .+?(?:\n|$)', f"## {subsection['title']}\n", content)
                                    
                                    # Final cleanup - ensure proper paragraph breaks
                                    content = content.strip()
                                    if not content.endswith('\n'):
                                        content += '\n'
                                    
                                    # Debug: Log the final content after cleaning
                                    print(f"    🔍 Final content preview: {content[:200]}...")
                                    logging.info(f"🔍 Batch {batch_id} final content: {content[:200]}...")
                                    
                                    # Validate and clean content using new validation function
                                    validated_content = validate_and_clean_content(content, subsection['title'])
                                    
                                    # Final validation: ensure the title is correct
                                    if not validated_content.startswith(f"## {subsection['title']}"):
                                        print(f"    ⚠️  Final validation: fixing title in validated content")
                                        logging.warning(f"⚠️  Batch {batch_id}: Final validation fixing title")
                                        # Remove any existing header and add correct one
                                        validated_content = re.sub(r'^#+\s*[^\n]*\n*', '', validated_content, flags=re.MULTILINE)
                                        validated_content = f"## {subsection['title']}\n\n{validated_content.strip()}"
                                    
                                    subsection["content"] = validated_content
                                    print(f"    ✅ Generated content: {len(validated_content)} chars")
                                    logging.info(f"✅ Batch {batch_id} content: {len(validated_content)} chars")
                                else:
                                    subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated from the available materials. Please refer to the original course materials for more information."
                                    print(f"    ⚠️  Insufficient content generated")
                                    logging.warning(f"⚠️  Batch {batch_id}: Insufficient content")
                            else:
                                subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated from the available materials. Please refer to the original course materials for more information."
                                print(f"    ⚠️  No content in response")
                                logging.warning(f"⚠️  Batch {batch_id}: No content in response")
                            
                            # Store quiz questions per subsection (not section level)
                            if "quiz" in parsed_result and isinstance(parsed_result["quiz"], list):
                                validated_quiz = validate_and_clean_quiz(parsed_result["quiz"], subsection['title'])
                                subsection["quiz"] = validated_quiz
                                print(f"    ✅ Generated {len(validated_quiz)} validated quiz questions")
                                logging.info(f"✅ Batch {batch_id} quiz: {len(validated_quiz)} questions")
                            else:
                                subsection["quiz"] = []
                                print(f"    ⚠️  No quiz questions generated")
                                logging.warning(f"⚠️  Batch {batch_id}: No quiz questions")
                            
                            # Store flashcards per subsection - validation will be done later in batch
                            if "flashcards" in parsed_result and isinstance(parsed_result["flashcards"], list):
                                subsection["flashcards"] = parsed_result["flashcards"]
                                print(f"    ✅ Generated {len(parsed_result['flashcards'])} flashcards (will validate later)")
                                logging.info(f"✅ Batch {batch_id} flashcards: {len(parsed_result['flashcards'])} cards")
                            else:
                                subsection["flashcards"] = []
                                print(f"    ⚠️  No flashcards generated")
                                logging.warning(f"⚠️  Batch {batch_id}: No flashcards")
                            
                            # CRITICAL: Preserve all rich metadata from architect for frontend delivery
                            try:
                                metadata_fields = [
                                    "suggested_content_type", "transitional_hook", "key_terms_for_retrieval",
                                    "critical_questions_to_answer", "enhancement_suggestions", "assessment_prompts"
                                ]
                                
                                preserved_metadata = {}
                                for field in metadata_fields:
                                    if field in subsection and subsection[field] is not None:  # From architect
                                        try:
                                            # Validate metadata field is serializable
                                            json.dumps(subsection[field])
                                            preserved_metadata[field] = subsection[field]
                                            logging.info(f"✅ Preserved metadata '{field}' for '{subsection.get('title', 'Unknown')}'")
                                        except (TypeError, ValueError) as e:
                                            logging.warning(f"⚠️  Skipped non-serializable metadata '{field}': {e}")
                                            continue
                                
                                # Add metadata to subsection for frontend delivery
                                if preserved_metadata:
                                    subsection["metadata"] = preserved_metadata
                                    print(f"    📋 Preserved {len(preserved_metadata)} metadata fields")
                                    logging.info(f"📋 Batch {batch_id} preserved metadata: {list(preserved_metadata.keys())}")
                                else:
                                    print(f"    ⚠️  No valid metadata fields found")
                                    logging.warning(f"⚠️  Batch {batch_id}: No metadata fields preserved")
                                    
                            except Exception as e:
                                print(f"    ❌ Error preserving metadata: {e}")
                                logging.error(f"❌ Batch {batch_id} metadata preservation error: {e}")
                                # Continue without metadata rather than failing
                                
                        except json.JSONDecodeError as json_error:
                            print(f"    ❌ Failed to parse JSON response: {json_error}")
                            print(f"    Raw response: {repr(combined_result)}")
                            logging.error(f"❌ Batch {batch_id} JSON parse error: {json_error}")
                            logging.error(f"❌ Batch {batch_id} raw response: {repr(combined_result)}")
                            
                            # Try to extract content manually if JSON parsing fails
                            try:
                                # Look for content field
                                content_match = re.search(r'"content":\s*"([^"]*(?:\\.[^"]*)*)"', combined_result)
                                if content_match:
                                    content = content_match.group(1).replace('\\"', '"').replace('\\n', '\n')
                                    if len(content) > 50:
                                        # Debug: Log the manually extracted content
                                        print(f"    🔍 Manually extracted content preview: {content[:200]}...")
                                        logging.info(f"🔍 Batch {batch_id} manual extraction: {content[:200]}...")
                                        
                                        # Apply the same conservative cleaning as successful cases
                                        # Remove escaped newlines and quotes first
                                        content = re.sub(r'\\n', '\n', content)  # Fix escaped newlines
                                        content = re.sub(r'\\"', '"', content)  # Fix escaped quotes
                                        
                                        # Only remove JSON artifacts if they're clearly not part of the content
                                        if content.startswith('"') and content.endswith('"'):
                                            content = content[1:-1]  # Remove surrounding quotes only
                                        elif content.startswith('{') and content.endswith('}'):
                                            # This might be a JSON object, extract content field if present
                                            try:
                                                json_content = json.loads(content)
                                                if isinstance(json_content, dict) and 'content' in json_content:
                                                    content = json_content['content']
                                            except:
                                                pass  # If it's not valid JSON, keep as is
                                        
                                        # Improve paragraph structure
                                        content = re.sub(r'\n{3,}', '\n\n', content)  # Normalize multiple newlines
                                        content = re.sub(r'([.!?])\s*([A-Z])', r'\1\n\n\2', content)  # Add breaks after sentences
                                        content = re.sub(r'\n\s*\n\s*\n', '\n\n', content)  # Clean up excessive spacing
                                        
                                        # Ensure content has proper structure
                                        if not content.startswith('#') and not content.startswith('##'):
                                            content = f"## {subsection['title']}\n\n{content}"
                                        
                                        # Final cleanup - ensure proper paragraph breaks
                                        content = content.strip()
                                        if not content.endswith('\n'):
                                            content += '\n'
                                        
                                        # Debug: Log the final manually extracted content
                                        print(f"    🔍 Final manual content preview: {content[:200]}...")
                                        logging.info(f"🔍 Batch {batch_id} final manual content: {content[:200]}...")
                                        
                                        # Validate that content is not empty or just whitespace
                                        if content.strip() and len(content.strip()) > 10:
                                            subsection["content"] = content
                                            print(f"    ✅ Extracted content manually: {len(content)} chars")
                                            logging.info(f"✅ Batch {batch_id} manual content extraction: {len(content)} chars")
                                        else:
                                            print(f"    ⚠️  Manually extracted content too short after cleaning: '{content}'")
                                            logging.warning(f"⚠️  Batch {batch_id}: Manual extraction too short after cleaning")
                                            subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated from the available materials. Please refer to the original course materials for more information."
                                    else:
                                        subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated from the available materials. Please refer to the original course materials for more information."
                                        print(f"    ⚠️  Manually extracted content too short")
                                        logging.warning(f"⚠️  Batch {batch_id}: Manual extraction too short")
                                else:
                                    subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated due to parsing error. Please refer to the original course materials for more information."
                                    print(f"    ❌ Could not extract content manually")
                                    logging.error(f"❌ Batch {batch_id}: Manual extraction failed")
                            except Exception as manual_error:
                                print(f"    ❌ Manual extraction failed: {manual_error}")
                                logging.error(f"❌ Batch {batch_id} manual extraction error: {manual_error}")
                                subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated due to parsing error. Please refer to the original course materials for more information."
                            
                            # Set empty quiz and flashcards for parsing errors
                            subsection["quiz"] = []
                            subsection["flashcards"] = []
                            
                    except asyncio.TimeoutError:
                        print(f"    ❌ LLM call timed out after 30 seconds")
                        logging.error(f"❌ Batch {batch_id} timed out after 30 seconds")
                        
                        # Try emergency fallback with gpt-3.5-turbo
                        try:
                            print(f"    🔄 Trying emergency fallback with gpt-3.5-turbo...")
                            logging.info(f"🔄 Batch {batch_id} trying emergency fallback")
                            
                            # Use a simplified but still structured prompt for emergency fallback
                            emergency_prompt = f"""Create educational content for: "{subsection['title']}"

Write 2-3 paragraphs explaining this topic. Include:
1. An introduction to the concept
2. Key details and examples
3. Practical applications or significance

Format as JSON:
{{
  "content": "## {subsection['title']}\\n\\n[Your content here with proper paragraph breaks]",
  "quiz": [
    {{
      "question": "What is the main concept of {subsection['title']}?",
      "options": ["Option 1", "Option 2", "Option 3", "Option 4"],
      "answer": "Option 1",
      "explanation": "This is correct because..."
    }}
  ],
  "flashcards": [
    {{
      "term": "Key Term",
      "definition": "Definition of the key term"
    }}
  ]
}}"""
                            
                            emergency_content = await asyncio.wait_for(
                                call_llm_async_with_retry(MODEL_CONFIG["emergency_fallback"], emergency_prompt, response_format="json_object", max_retries=1),
                                timeout=15.0  # 15 second timeout for emergency fallback
                            )
                            
                            # Parse emergency response
                            try:
                                emergency_parsed = json.loads(emergency_content)
                                if "content" in emergency_parsed and emergency_parsed["content"]:
                                    content = emergency_parsed["content"].strip()
                                    if content and len(content) > 50:
                                        # Ensure correct title
                                        if not content.startswith(f"## {subsection['title']}"):
                                            content = re.sub(r'^#+\s*[^\n]*\n*', '', content, flags=re.MULTILINE)
                                            content = f"## {subsection['title']}\n\n{content.strip()}"
                                        
                                        subsection["content"] = content
                                        subsection["quiz"] = emergency_parsed.get("quiz", [])
                                        subsection["flashcards"] = emergency_parsed.get("flashcards", [])
                                        print(f"    ✅ Emergency fallback succeeded: {len(content)} chars")
                                        logging.info(f"✅ Batch {batch_id} emergency fallback succeeded: {len(content)} chars")
                                    else:
                                        raise Exception("Emergency fallback produced insufficient content")
                                else:
                                    raise Exception("Emergency fallback missing content")
                                    
                            except Exception as parse_error:
                                print(f"    ❌ Emergency fallback parsing failed: {parse_error}")
                                logging.error(f"❌ Batch {batch_id} emergency fallback parsing failed: {parse_error}")
                                subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated due to timeout. Please refer to the original course materials for more information."
                                subsection["quiz"] = []
                                subsection["flashcards"] = []
                                
                        except Exception as emergency_error:
                            print(f"    ❌ Emergency fallback also failed: {emergency_error}")
                            logging.error(f"❌ Batch {batch_id} emergency fallback failed: {emergency_error}")
                            subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated due to timeout. Please refer to the original course materials for more information."
                            subsection["quiz"] = []
                            subsection["flashcards"] = []
                            
                    except Exception as e:
                        print(f"    ❌ LLM call failed: {e}")
                        logging.error(f"❌ Batch {batch_id} LLM call failed: {e}")
                        subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated due to an error: {e}. Please refer to the original course materials for more information."
                        subsection["quiz"] = []
                        subsection["flashcards"] = []
                    
                    # Update progress
                    completed_batches += 1
                    progress_percent = 60 + (completed_batches / total_batches) * 20
                    set_progress(progress_id, int(progress_percent), f"Generated content for {completed_batches}/{total_batches} subsections")
                    
                    logging.info(f"✅ Batch {batch_id} completed ({completed_batches}/{total_batches})")

                except Exception as e:
                    print(f"    ❌ Error in content generation: {e}")
                    logging.error(f"❌ Batch {batch_id} error: {e}")
                    for subsection in batch:
                        subsection["content"] = f"## {subsection['title']}\n\nContent for this topic could not be generated due to an error: {e}. Please refer to the original course materials for more information."
                        subsection["quiz"] = []
                        subsection["flashcards"] = []
                    completed_batches += 1

        # Generate all content in parallel, batched
        content_tasks = []
        for section_idx, section in enumerate(structure["sections"]):
            subsections = section["subsections"]
            for batch_start in range(0, len(subsections), BATCH_SIZE):
                batch = subsections[batch_start:batch_start+BATCH_SIZE]
                content_tasks.append(
                    generate_subsection_content_batch(section, batch, section_idx, batch_start)
                )
        if content_tasks:
            await asyncio.gather(*content_tasks)
        
        # After all content generation, validate and clean flashcards across all subsections
        # Track all flashcard terms to prevent duplicates across the entire course
        all_flashcard_terms = set()
        
        for section in structure["sections"]:
            for subsection in section["subsections"]:
                # Validate and clean flashcards for this subsection
                if "flashcards" in subsection:
                    validated_flashcards = validate_and_clean_flashcards(subsection["flashcards"], all_flashcard_terms)
                    subsection["flashcards"] = validated_flashcards
                    print(f"📚 Validated {len(validated_flashcards)} flashcards for subsection: {subsection['title']}")
                    logging.info(f"📚 Validated {len(validated_flashcards)} flashcards for: {subsection['title']}")
                else:
                    subsection["flashcards"] = []
        
        set_progress(progress_id, 100, "Course generation complete")
        print(f"✅ Content generation complete for all {total_subsections} subsections") # Print the number of subsections generated
        
        total_time = time.time() - start_time
        print(f"\n🎉 COURSE GENERATION COMPLETE!")
        print(f"⏱️  Total time: {total_time:.2f} seconds")
        print(f"📊 Final structure:")
        print(f"    Course: {structure['course_title']}")
        print(f"    Sections: {len(structure['sections'])}")
        print(f"    Subsections: {sum(len(s['subsections']) for s in structure['sections'])}")
        print(f"    Quiz questions: {sum(len(sub.get('quiz', [])) for s in structure['sections'] for sub in s['subsections'])}")
        print(f"    Flashcards: {sum(len(sub.get('flashcards', [])) for s in structure['sections'] for sub in s['subsections'])}")
        print(f"=== END COURSE GENERATION ===\n")
        
        # === METADATA PIPELINE VERIFICATION ===
        try:
            metadata_summary = {
                "sections_with_metadata": 0,
                "subsections_with_metadata": 0,
                "content_types_found": set(),
                "enhancement_types_found": set()
            }
            
            for section in structure.get("sections", []):
                try:
                    if section.get("metadata"):
                        metadata_summary["sections_with_metadata"] += 1
                    
                    for subsection in section.get("subsections", []):
                        try:
                            if subsection.get("metadata"):
                                metadata_summary["subsections_with_metadata"] += 1
                                
                                # Track content types safely
                                content_type = subsection.get("metadata", {}).get("suggested_content_type")
                                if content_type and isinstance(content_type, str):
                                    metadata_summary["content_types_found"].add(content_type)
                                
                                # Track enhancement types safely
                                enhancements = subsection.get("metadata", {}).get("enhancement_suggestions", [])
                                if isinstance(enhancements, list):
                                    for enhancement in enhancements:
                                        if isinstance(enhancement, dict) and enhancement.get("type"):
                                            metadata_summary["enhancement_types_found"].add(enhancement["type"])
                        except Exception as e:
                            logging.warning(f"⚠️  Error processing subsection metadata: {e}")
                            continue
                except Exception as e:
                    logging.warning(f"⚠️  Error processing section metadata: {e}")
                    continue
            
            # Convert sets to lists for JSON serialization
            metadata_summary["content_types_found"] = list(metadata_summary["content_types_found"])
            metadata_summary["enhancement_types_found"] = list(metadata_summary["enhancement_types_found"])
            
            print(f"📋 Metadata Pipeline Status: {metadata_summary['subsections_with_metadata']} subsections with metadata")
            logging.info(f"📋 Metadata pipeline verification: {metadata_summary}")
            
        except Exception as e:
            print(f"⚠️  Metadata verification encountered an error: {e}")
            logging.error(f"❌ Metadata pipeline verification error: {e}")
            # Continue with course generation even if verification fails
        
        # Save course to storage
        saved_course = add_course(course_id, structure)
        print(f"💾 Course saved with ID: {course_id}")
        
        return {
            "course_id": course_id,
            "course_data": structure,
            "saved_course": saved_course,
            "progress_id": progress_id
        }
        
    except HTTPException as e:
        # Re-raise HTTP exceptions
        set_progress(progress_id, 100, f"Error: {e.detail}", error=str(e.detail))
        raise
    except Exception as e:
        print(f"❌ Unexpected error during course generation: {e}")
        set_progress(progress_id, 100, "Error: An error occurred during course generation", error=str(e))
        raise HTTPException(status_code=500, detail="An error occurred during course generation")
    finally:
        # Always cleanup vector DB
        if vector_db:
            vector_db.cleanup()

# API endpoint to get all courses
@app.get("/api/courses")
async def get_courses():
    """Get all saved courses"""
    try:
        courses_data = load_courses()
        courses_list = []
        
        for course_id, course_info in courses_data["courses"].items():
            courses_list.append({
                "id": course_id,
                "title": course_info["title"],
                "created_at": course_info["created_at"],
                "sections_count": course_info["sections_count"],
                "subsections_count": course_info["subsections_count"]
            })
        
        # Sort by creation date (newest first)
        courses_list.sort(key=lambda x: x["created_at"], reverse=True)
        
        return {"courses": courses_list}
        
    except Exception as e:
        print(f"❌ Error getting courses: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve courses")

# API endpoint to get a specific course
@app.get("/api/courses/{course_id}")
async def get_course(course_id: str):
    """Get a specific course by ID"""
    try:
        courses_data = load_courses()
        
        if course_id not in courses_data["courses"]:
            raise HTTPException(status_code=404, detail="Course not found")
        
        course_info = courses_data["courses"][course_id]
        cleaned_course_data = recursively_clean_course_data(course_info["data"])
        return {
            "id": course_id,
            "title": course_info["title"],
            "created_at": course_info["created_at"],
            "sections_count": course_info["sections_count"],
            "subsections_count": course_info["subsections_count"],
            "course_data": cleaned_course_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error getting course {course_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve course")

# API endpoint to delete a course
@app.delete("/api/courses/{course_id}")
async def delete_course(course_id: str):
    """Delete a course by ID"""
    try:
        courses_data = load_courses()
        
        if course_id not in courses_data["courses"]:
            raise HTTPException(status_code=404, detail="Course not found")
        
        # Remove course from storage
        del courses_data["courses"][course_id]
        save_courses(courses_data)
        
        # Clean up vector DB collection if it exists
        try:
            collection_name = f"course_{course_id}"
            if chroma_client:
                chroma_client.delete_collection(collection_name)
            print(f"🧹 Cleaned up vector collection: {collection_name}")
        except Exception as e:
            print(f"⚠️  Failed to cleanup vector collection: {e}")
        
        return {"message": "Course deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error deleting course {course_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete course")

# API endpoint to submit quiz results
@app.post("/api/courses/{course_id}/sections/{section_idx}/subsections/{subsection_idx}/quiz")
async def submit_quiz_results(
    course_id: str,
    section_idx: int,
    subsection_idx: int,
    quiz_data: Dict[str, Any]
):
    """Submit quiz results for a subsection"""
    try:
        print(f"🎯 Quiz submission received:")
        print(f"  Course ID: {course_id}")
        print(f"  Section: {section_idx}")
        print(f"  Subsection: {subsection_idx}")
        print(f"  Quiz data: {quiz_data}")
        
        user_id = quiz_data.get("user_id", "default_user")
        quiz_results = quiz_data.get("quiz_results", [])
        
        print(f"  User ID: {user_id}")
        print(f"  Quiz results: {quiz_results}")
        
        # Validate quiz results format
        for result in quiz_results:
            if not isinstance(result, dict) or "question_index" not in result or "selected_answer" not in result or "is_correct" not in result:
                print(f"❌ Invalid quiz result format: {result}")
                raise HTTPException(status_code=400, detail="Invalid quiz result format")
        
        print(f"✅ Quiz results validation passed")
        
        # Update user progress
        updated_progress = update_quiz_progress(user_id, course_id, section_idx, subsection_idx, quiz_results)
        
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
        raise HTTPException(status_code=500, detail="Failed to submit quiz results")

# API endpoint to get user progress for a course
@app.get("/api/courses/{course_id}/progress")
async def get_course_progress(course_id: str, user_id: str = "default_user"):
    """Get user's progress for a specific course"""
    try:
        progress = get_user_course_progress(user_id, course_id)
        return progress
        
    except Exception as e:
        print(f"❌ Error getting course progress: {e}")
        raise HTTPException(status_code=500, detail="Failed to get course progress")

# API endpoint to get user progress for a specific subsection
@app.get("/api/courses/{course_id}/sections/{section_idx}/subsections/{subsection_idx}/progress")
async def get_subsection_progress(course_id: str, section_idx: int, subsection_idx: int, user_id: str = "default_user"):
    """Get user's progress for a specific subsection"""
    try:
        progress = get_user_subsection_progress(user_id, course_id, section_idx, subsection_idx)
        return progress
        
    except Exception as e:
        print(f"❌ Error getting subsection progress: {e}")
        raise HTTPException(status_code=500, detail="Failed to get subsection progress")

@app.get("/api/courses/{course_id}/metadata-verification")
async def verify_course_metadata(course_id: str):
    """Verify that course metadata is properly preserved and accessible"""
    try:
        courses_data = load_courses()
        
        if course_id not in courses_data["courses"]:
            raise HTTPException(status_code=404, detail="Course not found")
        
        course_data = courses_data["courses"][course_id]["data"]
        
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

def clean_markdown_content(text: str) -> str:
    """
    Robustly clean up markdown content for frontend rendering:
    - Replace all escaped quotes (\\") with normal quotes
    - Replace all double backslashes (\\\\) with single backslash
    - Remove stray backslashes before non-escape characters
    - Remove any null bytes or control characters
    - Normalize unicode quotes to ASCII quotes
    - Remove any unclosed escape sequences
    - Remove any remaining problematic escape sequences
    """
    if not isinstance(text, str):
        return text
    import re
    # Replace escaped quotes with normal quotes
    text = text.replace('\\"', '"')
    # Replace double backslashes with single backslash
    text = text.replace('\\\\', '\\')
    # Remove stray backslashes before non-escape characters (e.g., \, \a, etc. but not \\ or \")
    text = re.sub(r'\\([^"\\])', r'\1', text)
    # Remove null bytes and control characters
    text = re.sub(r'[\x00-\x1F\x7F]', '', text)
    # Normalize unicode quotes to ASCII
    text = text.replace('"', '"').replace("'", "'").replace(""", '"').replace(""", '"')
    # Remove any unclosed escape sequences (e.g., stray backslash at end)
    text = re.sub(r'\\$', '', text)
    # Remove any remaining problematic escape sequences 
    text = re.sub(r'\\(?![\\"\'\\])', '', text)
    return text

def clean_quiz_data(quiz_list):
    if not isinstance(quiz_list, list):
        return quiz_list
    cleaned = []
    for q in quiz_list:
        if not isinstance(q, dict):
            cleaned.append(q)
            continue
        new_q = dict(q)
        for k in ["question", "answer"]:
            if k in new_q:
                new_q[k] = clean_markdown_content(new_q[k])
        if "options" in new_q and isinstance(new_q["options"], list):
            new_q["options"] = [clean_markdown_content(opt) for opt in new_q["options"]]
        if "explanations" in new_q and isinstance(new_q["explanations"], dict):
            new_q["explanations"] = {clean_markdown_content(k): clean_markdown_content(v) for k, v in new_q["explanations"].items()}
        cleaned.append(new_q)
    return cleaned

def clean_flashcards_data(flashcards_list):
    if not isinstance(flashcards_list, list):
        return flashcards_list
    cleaned = []
    for f in flashcards_list:
        if not isinstance(f, dict):
            cleaned.append(f)
            continue
        new_f = dict(f)
        for k in ["term", "definition"]:
            if k in new_f:
                new_f[k] = clean_markdown_content(new_f[k])
        cleaned.append(new_f)
    return cleaned

def recursively_clean_course_data(course_data):
    """Recursively clean all content, quiz, and flashcard fields in course data."""
    if isinstance(course_data, dict):
        new_data = {}
        for k, v in course_data.items():
            if k == "content":
                new_data[k] = clean_markdown_content(v)
            elif k == "quiz":
                new_data[k] = clean_quiz_data(v)
            elif k == "flashcards":
                new_data[k] = clean_flashcards_data(v)
            else:
                new_data[k] = recursively_clean_course_data(v)
        return new_data
    elif isinstance(course_data, list):
        return [recursively_clean_course_data(item) for item in course_data]
    else:
        return course_data

# --- PATCH CONTENT GENERATION ---
# In the content generation section, after content/quiz/flashcards are set for each subsection:
# subsection["content"] = clean_markdown_content(subsection["content"])
# subsection["quiz"] = clean_quiz_data(subsection["quiz"])
# subsection["flashcards"] = clean_flashcards_data(subsection["flashcards"])
#
# --- PATCH COURSE RETRIEVAL ENDPOINTS ---
# In get_course and get_courses, clean the course data before returning.
#
# For get_course:
# course_info = courses_data["courses"][course_id]
# cleaned_course_data = recursively_clean_course_data(course_info["data"])
# return { ... , "course_data": cleaned_course_data }
#
# For get_courses, if returning course_data, clean it as well.
#
# For any other endpoint returning course content, apply recursively_clean_course_data as needed.