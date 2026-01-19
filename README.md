# Luminate

**Rethinking Learning** - Transform any PDF into an interactive, AI-powered course.

Luminate is an intelligent course generator that transforms PDF documents into structured learning experiences using AI. Upload your documents, and Luminate creates comprehensive courses with sections, quizzes, flashcards, and progress tracking.

## Features

- **PDF to Course Conversion** - Upload any PDF and get a structured course with sections and subsections
- **Multi-Provider AI** - Leverages OpenAI, Anthropic (Claude), and Google (Gemini) for optimal quality
- **Interactive Quizzes** - Auto-generated multiple-choice questions with explanations
- **Flashcards** - Spaced repetition study cards for each topic
- **Progress Tracking** - Track your learning progress with competency scores
- **Real-Time Generation** - Watch your course build in real-time via Server-Sent Events
- **PDF Export** - Export courses as PDF for offline study
- **User Authentication** - Secure authentication via Supabase

## Tech Stack

### Frontend
- **Next.js 15** with App Router and Turbopack
- **React 19** with TypeScript
- **Tailwind CSS 3.4** for styling
- **Supabase** for authentication

### Backend
- **FastAPI** Python web framework
- **ChromaDB** for vector embeddings and semantic search
- **Sentence-Transformers** for text embeddings
- **Multi-LLM Support**: OpenAI GPT-4, Anthropic Claude, Google Gemini
- **PyMuPDF** and **Azure Document Intelligence** for PDF processing

## Prerequisites

- **Node.js 18+** (recommended: 20+)
- **Python 3.11+**
- **API Keys** for at least one LLM provider:
  - OpenAI API key
  - Anthropic API key (optional)
  - Google AI API key (optional)
- **Supabase** account (for authentication and storage)

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/yourusername/luminate.git
cd luminate
```

### 2. Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
source venv/bin/activate  # macOS/Linux
# or
venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt
```

### 3. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install
```

### 4. Environment Configuration

#### Backend (`backend/.env`)

Create a `.env` file in the backend directory:

```env
# Required: At least one LLM provider
OPENAI_API_KEY=sk-your-openai-key

# Optional: Additional LLM providers for fallback
ANTHROPIC_API_KEY=sk-ant-your-anthropic-key
GOOGLE_API_KEY=your-google-ai-key

# Supabase (required for auth and storage)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your-anon-key

# Optional: Azure Document Intelligence for OCR
AZURE_DOCUMENT_ENDPOINT=https://your-resource.cognitiveservices.azure.com
AZURE_DOCUMENT_KEY=your-azure-key

# CORS (for production)
FRONTEND_URL=http://localhost:3000
```

#### Frontend (`frontend/.env.local`)

Create a `.env.local` file in the frontend directory:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-anon-key
```

### 5. Database Setup (Supabase)

Run the SQL schema in your Supabase project:

```sql
-- Courses table
CREATE TABLE courses (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  title TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  data JSONB,
  sections_count INTEGER,
  subsections_count INTEGER
);

-- User progress table
CREATE TABLE user_progress (
  id SERIAL PRIMARY KEY,
  user_id TEXT NOT NULL,
  course_id TEXT NOT NULL,
  section_idx INTEGER,
  subsection_idx INTEGER,
  quiz_results JSONB,
  competency_score REAL,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(user_id, course_id, section_idx, subsection_idx)
);

-- Course progress table
CREATE TABLE course_progress (
  id SERIAL PRIMARY KEY,
  user_id TEXT NOT NULL,
  course_id TEXT NOT NULL,
  sections JSONB,
  competency_score REAL,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(user_id, course_id)
);

-- Enable Row Level Security
ALTER TABLE courses ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE course_progress ENABLE ROW LEVEL SECURITY;

-- RLS Policies
CREATE POLICY "Users can only access their own courses"
  ON courses FOR ALL USING (auth.uid()::text = user_id);

CREATE POLICY "Users can only access their own progress"
  ON user_progress FOR ALL USING (auth.uid()::text = user_id);

CREATE POLICY "Users can only access their own course progress"
  ON course_progress FOR ALL USING (auth.uid()::text = user_id);
```

## Running the Application

### Start the Backend

```bash
cd backend
source venv/bin/activate  # if not already activated
uvicorn app:app --reload --port 8000
```

The API will be available at `http://localhost:8000` with interactive docs at `http://localhost:8000/docs`.

### Start the Frontend

```bash
cd frontend
npm run dev
```

The application will be available at `http://localhost:3000`.

## Usage

1. **Sign Up / Log In** - Create an account or sign in via the landing page
2. **Upload PDF** - Click "Create Course" and upload your PDF document (max 250MB, 200 pages)
3. **Wait for Generation** - Watch real-time progress as AI generates your course structure and content
4. **Learn** - Navigate through sections, read content, take quizzes, and review flashcards
5. **Track Progress** - Your quiz results and competency scores are saved automatically
6. **Export** - Download your course as a PDF for offline study

## Project Structure

```
luminate/
├── frontend/                   # Next.js React application
│   ├── app/                   # App Router pages
│   │   ├── page.tsx          # Landing page
│   │   └── dashboard/        # Main application
│   ├── components/           # React components
│   │   ├── auth/            # Authentication forms
│   │   ├── course/          # Course viewer components
│   │   ├── quiz/            # Quiz interface
│   │   └── upload/          # File upload
│   ├── contexts/            # React contexts
│   ├── services/            # API client services
│   └── types/               # TypeScript interfaces
│
├── backend/                   # FastAPI Python server
│   ├── app.py               # Main application entry
│   ├── config/              # Configuration
│   │   └── settings.py      # Model and environment config
│   ├── routes/              # API endpoints
│   │   ├── course_routes.py # Course CRUD operations
│   │   └── progress_routes.py # Progress tracking
│   ├── services/            # Business logic
│   │   ├── llm_service.py   # Multi-provider LLM calls
│   │   ├── vector_service.py # ChromaDB operations
│   │   ├── course_service.py # Course generation
│   │   └── pdf_service.py   # PDF extraction
│   ├── middleware/          # Auth middleware
│   └── utils/               # Utility functions
│
└── setup_supabase_tables.sql # Database schema
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/generate-course` | Generate course from PDF |
| GET | `/api/courses` | List user's courses |
| GET | `/api/courses/{id}` | Get course details |
| DELETE | `/api/courses/{id}` | Delete a course |
| GET | `/api/generate-course/progress/{id}` | SSE progress stream |
| POST | `/api/quiz-progress` | Update quiz results |
| GET | `/api/health` | Health check |

## Configuration

### LLM Model Selection

Luminate uses different models for different tasks (configurable in `backend/config/settings.py`):

| Task | Default Model | Purpose |
|------|--------------|---------|
| Structure Generation | Gemini 2.5 Pro | Large context for document analysis |
| Content Generation | Claude 4 Sonnet | High-quality educational content |
| Quiz Generation | GPT-4.1 Mini | Structured JSON output |
| Classification | GPT-4.1 Nano | Fast, simple tasks |

### PDF Processing

- **Default**: PyMuPDF for text extraction
- **OCR Fallback**: Azure Document Intelligence for scanned documents
- **Limits**: 250MB file size, 200 pages maximum

## Deployment

### Docker

```bash
# Backend
cd backend
docker build -t luminate-backend .
docker run -p 8000:8000 --env-file .env luminate-backend

# Frontend
cd frontend
docker build -t luminate-frontend .
docker run -p 3000:3000 luminate-frontend
```

### Google Cloud Run

```bash
# Deploy backend
cd backend
gcloud run deploy luminate-backend \
  --source . \
  --region us-central1 \
  --memory 2Gi \
  --timeout 3600

# Deploy frontend
cd frontend
gcloud run deploy luminate-frontend \
  --source . \
  --region us-central1
```

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add some amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## Authors

- **Max Fortner** - [GitHub](https://github.com/maxfortner)
- **Garret Duo** - [GitHub](https://github.com/garretduo)

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- [OpenAI](https://openai.com) for GPT models
- [Anthropic](https://anthropic.com) for Claude models
- [Google](https://ai.google.dev) for Gemini models
- [Supabase](https://supabase.com) for authentication and database
- [ChromaDB](https://trychroma.com) for vector storage
