-- Setup script for Supabase database tables
-- Run this in your Supabase SQL Editor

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

-- Create RLS policies (handle UUID to TEXT conversion properly)
CREATE POLICY IF NOT EXISTS "Users can only access their own courses" 
ON courses FOR ALL USING (auth.uid() = user_id::uuid);

CREATE POLICY IF NOT EXISTS "Users can only access their own progress"
ON user_progress FOR ALL USING (auth.uid() = user_id::uuid);

CREATE POLICY IF NOT EXISTS "Users can only access their own course progress"
ON course_progress FOR ALL USING (auth.uid() = user_id::uuid);

-- Grant necessary permissions
GRANT ALL ON courses TO authenticated;
GRANT ALL ON user_progress TO authenticated;  
GRANT ALL ON course_progress TO authenticated;
GRANT USAGE ON SEQUENCE user_progress_id_seq TO authenticated;
GRANT USAGE ON SEQUENCE course_progress_id_seq TO authenticated;