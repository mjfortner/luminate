"""
Supabase database service for persistent storage
"""
import os
import json
from datetime import datetime
from typing import Dict, List, Any, Optional
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

class SupabaseService:
    def __init__(self):
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_ANON_KEY")
        
        if not url or not key:
            raise ValueError("SUPABASE_URL and SUPABASE_ANON_KEY must be set in environment variables")
        
        self.supabase: Client = create_client(url, key)
        print(f"✅ Supabase client initialized: {url}")

    # ------------------------------------------------------------------
    # Helper to run queries on behalf of the signed-in user
    # ------------------------------------------------------------------
    def _client_for_jwt(self, jwt: Optional[str] = None) -> Client:
        """Return a PostgREST client that carries the caller's JWT.

        If *jwt* is None we fall back to the base client (anon key).  All
        server-side routes that operate on behalf of a user SHOULD pass the
        raw access token so that Row-Level-Security policies evaluate against
        `auth.uid()`.  Using the anon key without a JWT will cause writes to
        fail when RLS expects a matching user_id.
        """
        if jwt:
            return self.supabase.postgrest.auth(jwt)
        return self.supabase

    async def initialize_tables(self):
        """Initialize database tables if they don't exist"""
        try:
            # Check if tables exist by trying a simple query
            await self.get_user_courses("test")
            print("✅ Database tables already exist")
        except Exception as e:
            print(f"⚠️ Tables may not exist: {e}")
            print("📝 Please create tables manually in Supabase dashboard")
            print("""
Required SQL to run in Supabase SQL Editor:

-- Create courses table
CREATE TABLE IF NOT EXISTS courses (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    sections_count INTEGER DEFAULT 0,
    subsections_count INTEGER DEFAULT 0,
    data JSONB NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Create user_progress table  
CREATE TABLE IF NOT EXISTS user_progress (
    id SERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    course_id TEXT NOT NULL,
    section_idx INTEGER NOT NULL,
    subsection_idx INTEGER NOT NULL,
    quiz_results JSONB,
    competency_score REAL DEFAULT 0.0,
    last_updated TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, course_id, section_idx, subsection_idx)
);

-- Create course_progress table (for overall course progress)
CREATE TABLE IF NOT EXISTS course_progress (
    id SERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    course_id TEXT NOT NULL,
    sections JSONB,
    competency_score REAL DEFAULT 0.0,
    last_updated TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, course_id)
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS courses_user_id_idx ON courses(user_id);
CREATE INDEX IF NOT EXISTS user_progress_user_course_idx ON user_progress(user_id, course_id);
CREATE INDEX IF NOT EXISTS course_progress_user_course_idx ON course_progress(user_id, course_id);

-- Enable Row Level Security (RLS)
ALTER TABLE courses ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE course_progress ENABLE ROW LEVEL SECURITY;

-- Create RLS policies
CREATE POLICY IF NOT EXISTS "Users can only access their own courses" 
ON courses FOR ALL USING (auth.uid()::text = user_id);

CREATE POLICY IF NOT EXISTS "Users can only access their own progress"
ON user_progress FOR ALL USING (auth.uid()::text = user_id);

CREATE POLICY IF NOT EXISTS "Users can only access their own course progress"
ON course_progress FOR ALL USING (auth.uid()::text = user_id);
            """)

    # Course operations
    async def create_course(self, course_id: str, course_data: Dict[str, Any], user_id: str, jwt: Optional[str] = None) -> Dict[str, Any]:
        """Create a new course"""
        course_record = {
            "id": course_id,
            "user_id": user_id,
            "title": course_data.get("course_title", "Untitled Course"),
            "sections_count": len(course_data.get("sections", [])),
            "subsections_count": sum(len(s.get("subsections", [])) for s in course_data.get("sections", [])),
            "data": course_data,
            "created_at": datetime.now().isoformat(),
        }
        
        try:
            client = self._client_for_jwt(jwt)
            result = client.table("courses").insert(course_record).execute()
            print(f"✅ Course created in Supabase: {course_id}")
            return result.data[0] if result.data else course_record
        except Exception as e:
            print(f"❌ Error creating course in Supabase: {e}")
            raise

    async def get_user_courses(self, user_id: str, jwt: Optional[str] = None) -> Dict[str, Any]:
        """Get all courses belonging to a user"""
        try:
            client = self._client_for_jwt(jwt)
            result = client.table("courses").select("*").eq("user_id", user_id).execute()
            
            courses = {}
            for row in result.data:
                courses[row["id"]] = {
                    "id": row["id"],
                    "title": row["title"],
                    "created_at": row["created_at"],
                    "sections_count": row["sections_count"],
                    "subsections_count": row["subsections_count"],
                    "user_id": row["user_id"],
                    "data": row["data"]
                }
            
            return {"courses": courses}
        except Exception as e:
            print(f"❌ Error getting user courses: {e}")
            return {"courses": {}}

    async def count_user_courses(self, user_id: str, jwt: Optional[str] = None) -> int:
        """Count courses belonging to a user (for quota enforcement)"""
        try:
            client = self._client_for_jwt(jwt)
            result = client.table("courses").select("id", count="exact").eq("user_id", user_id).execute()
            return result.count or 0
        except Exception as e:
            print(f"❌ Error counting user courses: {e}")
            return 0

    async def get_gallery_courses(self, jwt: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get all courses across all users (anonymized, for shared gallery view)"""
        try:
            client = self._client_for_jwt(jwt)
            result = client.table("courses").select("id,title,created_at,sections_count,subsections_count").order("created_at", desc=True).execute()
            return result.data or []
        except Exception as e:
            print(f"❌ Error getting gallery courses: {e}")
            return []

    async def get_course_by_id(self, course_id: str, jwt: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Get a course by ID regardless of owner (used for gallery viewing)"""
        try:
            client = self._client_for_jwt(jwt)
            result = client.table("courses").select("*").eq("id", course_id).execute()
            if result.data:
                row = result.data[0]
                return {
                    "id": row["id"],
                    "title": row["title"],
                    "created_at": row["created_at"],
                    "sections_count": row["sections_count"],
                    "subsections_count": row["subsections_count"],
                    "user_id": row["user_id"],
                    "data": row["data"]
                }
            return None
        except Exception as e:
            print(f"❌ Error getting course by id: {e}")
            return None

    async def get_user_course(self, user_id: str, course_id: str, jwt: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Get a specific course belonging to a user"""
        try:
            client = self._client_for_jwt(jwt)
            result = client.table("courses").select("*").eq("user_id", user_id).eq("id", course_id).execute()
            
            if result.data:
                row = result.data[0]
                return {
                    "id": row["id"],
                    "title": row["title"],
                    "created_at": row["created_at"],
                    "sections_count": row["sections_count"],
                    "subsections_count": row["subsections_count"],
                    "user_id": row["user_id"],
                    "data": row["data"]
                }
            return None
        except Exception as e:
            print(f"❌ Error getting user course: {e}")
            return None

    async def update_user_course(self, user_id: str, course_id: str, updates: Dict[str, Any], jwt: Optional[str] = None) -> bool:
        """Update a course belonging to a user"""
        try:
            # Handle nested updates
            update_data = {}
            for key, value in updates.items():
                if key == "data.course_title" and "data" in updates:
                    # Handle nested course title update
                    continue  # This will be handled separately
                else:
                    update_data[key] = value

            client = self._client_for_jwt(jwt)
            result = client.table("courses").update(update_data).eq("user_id", user_id).eq("id", course_id).execute()
            return len(result.data) > 0
        except Exception as e:
            print(f"❌ Error updating user course: {e}")
            return False

    async def delete_user_course(self, user_id: str, course_id: str, jwt: Optional[str] = None) -> bool:
        """Delete a course belonging to a user (requires JWT for RLS)"""
        try:
            client = self._client_for_jwt(jwt)
            # Also delete related progress data
            client.table("user_progress").delete().eq("user_id", user_id).eq("course_id", course_id).execute()
            client.table("course_progress").delete().eq("user_id", user_id).eq("course_id", course_id).execute()

            # Delete the course
            result = client.table("courses").delete().eq("user_id", user_id).eq("id", course_id).execute()
            return len(result.data) > 0
        except Exception as e:
            print(f"❌ Error deleting user course: {e}")
            return False

    # Progress operations
    async def update_quiz_progress(self, user_id: str, course_id: str, section_idx: int, 
                                   subsection_idx: int, quiz_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Update user's quiz progress for a specific subsection"""
        try:
            # Calculate subsection competency
            competency_score = self._calculate_subsection_competency(quiz_results)
            
            # Upsert subsection progress
            progress_data = {
                "user_id": user_id,
                "course_id": course_id,
                "section_idx": section_idx,
                "subsection_idx": subsection_idx,
                "quiz_results": quiz_results,
                "competency_score": competency_score,
                "last_updated": datetime.now().isoformat()
            }
            
            self.supabase.table("user_progress").upsert(progress_data).execute()
            
            # Recalculate and update overall course progress
            await self._update_course_progress(user_id, course_id)
            
            # Return updated progress
            return await self.get_user_course_progress(user_id, course_id)
            
        except Exception as e:
            print(f"❌ Error updating quiz progress: {e}")
            raise

    async def get_user_course_progress(self, user_id: str, course_id: str) -> Dict[str, Any]:
        """Get user's progress for a specific course"""
        try:
            result = self.supabase.table("course_progress").select("*").eq("user_id", user_id).eq("course_id", course_id).execute()
            
            if result.data:
                progress = result.data[0]
                return {
                    "sections": progress["sections"] or {},
                    "competency_score": progress["competency_score"],
                    "last_updated": progress["last_updated"]
                }
            
            return {"sections": {}, "competency_score": 0.0, "last_updated": None}
            
        except Exception as e:
            print(f"❌ Error getting course progress: {e}")
            return {"sections": {}, "competency_score": 0.0, "last_updated": None}

    async def get_user_subsection_progress(self, user_id: str, course_id: str, 
                                           section_idx: int, subsection_idx: int) -> Dict[str, Any]:
        """Get user's progress for a specific subsection"""
        try:
            result = self.supabase.table("user_progress").select("*").eq("user_id", user_id).eq("course_id", course_id).eq("section_idx", section_idx).eq("subsection_idx", subsection_idx).execute()
            
            if result.data:
                progress = result.data[0]
                return {
                    "quiz_results": progress["quiz_results"] or [],
                    "competency_score": progress["competency_score"],
                    "last_updated": progress["last_updated"]
                }
            
            return {"quiz_results": [], "competency_score": 0.0, "last_updated": None}
            
        except Exception as e:
            print(f"❌ Error getting subsection progress: {e}")
            return {"quiz_results": [], "competency_score": 0.0, "last_updated": None}

    async def _update_course_progress(self, user_id: str, course_id: str):
        """Update overall course progress based on subsection progress"""
        try:
            # Get course data to know structure
            course = await self.get_user_course(user_id, course_id)
            if not course:
                return
            
            # Get all progress for this course
            progress_result = self.supabase.table("user_progress").select("*").eq("user_id", user_id).eq("course_id", course_id).execute()
            
            # Build sections structure
            sections = {}
            course_data = course["data"]
            total_sections = len(course_data.get("sections", []))
            
            for section_idx in range(total_sections):
                section = course_data["sections"][section_idx]
                total_subsections = len(section.get("subsections", []))
                
                subsections = {}
                subsection_scores = []
                
                for subsection_idx in range(total_subsections):
                    # Find progress for this subsection
                    subsection_progress = None
                    for p in progress_result.data:
                        if p["section_idx"] == section_idx and p["subsection_idx"] == subsection_idx:
                            subsection_progress = p
                            break
                    
                    if subsection_progress:
                        subsections[str(subsection_idx)] = {
                            "quiz_results": subsection_progress["quiz_results"],
                            "competency_score": subsection_progress["competency_score"],
                            "last_updated": subsection_progress["last_updated"]
                        }
                        subsection_scores.append(subsection_progress["competency_score"])
                    else:
                        subsection_scores.append(0.0)
                
                section_competency = sum(subsection_scores) / total_subsections if total_subsections > 0 else 0.0
                sections[str(section_idx)] = {
                    "subsections": subsections,
                    "competency_score": section_competency
                }
            
            # Calculate overall course competency
            section_scores = [sections[str(i)]["competency_score"] for i in range(total_sections)]
            course_competency = sum(section_scores) / total_sections if total_sections > 0 else 0.0
            
            # Upsert course progress
            course_progress_data = {
                "user_id": user_id,
                "course_id": course_id,
                "sections": sections,
                "competency_score": course_competency,
                "last_updated": datetime.now().isoformat()
            }
            
            self.supabase.table("course_progress").upsert(course_progress_data).execute()
            
        except Exception as e:
            print(f"❌ Error updating course progress: {e}")

    def _calculate_subsection_competency(self, quiz_results: List[Dict[str, Any]]) -> float:
        """Calculate competency score for a subsection based on quiz results"""
        if not quiz_results:
            return 0.0
        
        correct_answers = sum(1 for result in quiz_results if result.get("is_correct", False))
        total_questions = len(quiz_results)
        
        return (correct_answers / total_questions) * 100.0 if total_questions > 0 else 0.0

# Global instance
supabase_service = SupabaseService()