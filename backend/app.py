import os
import nltk
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config.settings import CORS_ORIGINS
from routes.course_routes import router as course_router
from routes.progress_routes import router as progress_router 
from routes.health_routes import router as health_router
from routes.debug_routes import router as debug_router
from utils.logging_utils import setup_logging

# Suppress tokenizer parallelism warning
os.environ["TOKENIZERS_PARALLELISM"] = "false"

# Initialize logging
llm_logger = setup_logging()

# Initialize NLP libraries for semantic chunking
try:
    # Disable SSL verification for NLTK downloads (for corporate environments)
    import ssl
    try:
        _create_unverified_https_context = ssl._create_unverified_context
    except AttributeError:
        pass
    else:
        ssl._create_default_https_context = _create_unverified_https_context
    
    # Download required NLTK data with error handling and timeout
    nltk_data = ['averaged_perceptron_tagger_eng', 'punkt_tab', 'punkt', 'stopwords', 'wordnet']
    for data in nltk_data:
        try:
            import signal
            def timeout_handler(signum, frame):
                raise TimeoutError("NLTK download timeout")
            
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(10)  # 10 second timeout per download
            
            nltk.download(data, quiet=True)
            signal.alarm(0)  # Cancel alarm
        except (Exception, TimeoutError) as e:
            signal.alarm(0)  # Cancel alarm
            print(f"⚠️  Warning: Could not download NLTK {data}: {e}")
            # Continue without this data - app will download on-demand later
    
    print("✅ NLTK initialized successfully")
except Exception as e:
    print(f"⚠️  Warning: Could not initialize NLTK: {e}")

# Create FastAPI app
app = FastAPI(
    title="Byndr Course Generator API",
    description="AI-powered course generation from PDF documents",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(course_router, tags=["courses"])
app.include_router(progress_router, tags=["progress"])
app.include_router(health_router, tags=["health"])
app.include_router(debug_router, tags=["debug"])

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "Byndr Course Generator API",
        "version": "1.0.0",
        "status": "running"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)