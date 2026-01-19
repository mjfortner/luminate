# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Luminate is an AI-powered course generator that transforms PDF documents into interactive learning experiences. The application consists of:

- **Frontend**: Next.js 15 with React 19, TypeScript, and Tailwind CSS
- **Backend**: FastAPI Python server with OpenAI integration, ChromaDB vector database, and PDF processing

## Architecture

### Frontend Architecture (`/frontend/`)
- **Framework**: Next.js 15 with App Router
- **UI**: React 19 with TypeScript, Tailwind CSS v4
- **Key Components**: Single-page application with course viewer, quiz system, and progress tracking
- **State Management**: React hooks (useState, useEffect) for local state
- **API Communication**: Fetch API to backend at `http://localhost:8000`

### Backend Architecture (`/backend/`)
- **Framework**: FastAPI with async/await patterns
- **AI Integration**: OpenAI GPT models (gpt-4o for structure, gpt-4o-mini for content)
- **Vector Database**: ChromaDB with sentence-transformers for semantic search
- **PDF Processing**: PyMuPDF for text extraction
- **Data Storage**: JSON files for courses and user progress
- **Logging**: Comprehensive logging to files in `/logs/` directory

### Data Flow
1. Users upload PDF files through the frontend
2. Backend extracts text and creates vector embeddings
3. AI generates course structure from document analysis
4. Content, quizzes, and flashcards are generated per subsection
5. Real-time progress tracking via Server-Sent Events (SSE)
6. User progress and competency scores are tracked per subsection

## Development Commands

### Frontend Development
```bash
cd frontend
npm run dev          # Start development server with Turbopack
npm run build        # Build for production
npm run start        # Start production server
npm run lint         # Run ESLint
```

### Backend Development
```bash
cd backend
python -m venv venv                    # Create virtual environment
source venv/bin/activate              # Activate virtual environment (macOS/Linux)
pip install -r requirements.txt       # Install dependencies
uvicorn app:app --reload --port 8000   # Start development server
```

### Environment Setup
- Frontend runs on `http://localhost:3000`
- Backend runs on `http://localhost:8000`
- Backend requires `.env` file with `OPENAI_API_KEY`
- ChromaDB persists to `./chroma_db/` directory

## Key Implementation Details

### Course Generation Process
1. **Document Processing**: PDF text extraction with security limits (50MB, 200 pages)
2. **Vector Storage**: Text chunked into 1000-character segments with 200-character overlap
3. **Structure Generation**: AI analyzes representative chunks to create course outline
4. **Content Generation**: Context-aware generation using vector similarity search
5. **Progress Tracking**: Real-time updates via SSE endpoints

### Data Models
- **CourseData**: Nested structure with sections → subsections → content/quiz/flashcards
- **User Progress**: Competency scoring at subsection, section, and course levels
- **Quiz Results**: Tracked per question with correctness validation

### Rate Limiting & Error Handling
- Dynamic rate limiting based on OpenAI API responses
- Retry logic with exponential backoff
- Fallback content generation on timeouts
- Comprehensive error logging to separate log files

### Security Considerations
- File upload validation (PDF only, size limits)
- Input sanitization for user data
- Rate limiting for API calls
- No sensitive data in logs or responses

## Testing and Quality Assurance

### Frontend Testing
- No specific test framework configured
- Manual testing recommended for UI interactions
- Browser console for debugging API calls

### Backend Testing
- Manual testing via FastAPI automatic documentation at `/docs`
- Log files in `/logs/` directory for debugging
- Progress tracking can be monitored via SSE endpoints

### Code Quality
- TypeScript strict mode enabled
- ESLint configured for frontend
- Python type hints used throughout backend
- Comprehensive logging and error handling

## Common Development Patterns

### Frontend Patterns
- Functional components with hooks
- TypeScript interfaces for type safety
- Conditional rendering based on state
- Event handling for file uploads and form submissions

### Backend Patterns
- Async/await for all I/O operations
- Exception handling with HTTPException
- Input validation and sanitization
- Structured logging with timestamps

### API Integration
- RESTful endpoints with clear HTTP status codes
- JSON request/response format
- CORS enabled for local development
- Error responses with detailed messages

## Deployment Considerations

### Frontend Deployment
- Static export capable with `next build`
- Environment variables for API endpoint configuration
- Tailwind CSS build optimization

### Backend Deployment
- ASGI server compatible (uvicorn/gunicorn)
- Environment variables for API keys and configuration
- Persistent storage required for ChromaDB and JSON files
- Log rotation recommended for production

This codebase emphasizes AI-powered content generation with robust error handling and user progress tracking.

## Post-Alpha Security Roadmap

⚠️ **CRITICAL: Complete before beta/production deployment**

### Phase 1: Authentication Security (High Priority)
- [ ] **Enable JWT signature verification** in `/backend/middleware/auth_middleware.py`
  - Remove `options={"verify_signature": False}`
  - Implement proper JWKS validation with Supabase public keys
  - Add proper error handling for invalid tokens

- [ ] **Fix hardcoded secrets** 
  - Remove fallback JWT secret ("fallback-secret")
  - Use proper environment variable management
  - Implement secret rotation capability

### Phase 2: Database Migration (High Priority)  
- [ ] **Migrate from JSON files to Supabase database**
  - Create `courses` table with proper schema
  - Create `user_progress` table with foreign key relationships
  - Migrate existing JSON data to database

- [ ] **Implement Row Level Security (RLS) policies**
  ```sql
  -- Example policies to implement:
  CREATE POLICY "Users can only access their own courses" 
  ON courses FOR ALL USING (auth.uid() = user_id);
  
  CREATE POLICY "Users can only access their own progress" 
  ON user_progress FOR ALL USING (auth.uid() = user_id);
  ```

### Phase 3: Infrastructure Security (Medium Priority)
- [ ] **Enable frontend middleware authentication**
  - Uncomment auth logic in `/frontend/middleware.ts`
  - Implement proper route protection

- [ ] **Add comprehensive error handling**
  - Remove detailed error messages in production
  - Implement proper logging without sensitive data exposure
  - Add rate limiting on authentication endpoints

- [ ] **Security headers and CORS**
  - Implement proper CORS policies
  - Add security headers (CSP, HSTS, etc.)
  - Enable HTTPS enforcement

### Phase 4: Monitoring & Compliance (Low Priority)
- [ ] **Audit logging**
  - Log all data access attempts
  - Implement user action tracking
  - Add failed authentication monitoring

- [ ] **Data encryption**
  - Encrypt sensitive data at rest
  - Implement proper backup encryption
  - Add data retention policies

### Current Alpha Status: ✅ ACCEPTABLE
- User isolation works correctly at application level
- Authentication required for all endpoints  
- No cross-user data leakage
- Suitable for trusted alpha testers with non-sensitive data

### Security Risk Assessment:
- **Alpha Testing**: ✅ Low risk (controlled environment, trusted users)
- **Beta Testing**: ❌ High risk (requires Phase 1 & 2 completion)  
- **Production**: ❌ Critical risk (requires all phases completed)