-- Tester gallery: allow any authenticated user to READ any course,
-- but keep INSERT / UPDATE / DELETE locked to the owner.
-- Run this in the Supabase SQL editor.

DROP POLICY IF EXISTS "Users can only access their own courses" ON courses;

CREATE POLICY "Authenticated users can read all courses"
ON courses FOR SELECT
USING (auth.role() = 'authenticated');

CREATE POLICY "Users can insert their own courses"
ON courses FOR INSERT
WITH CHECK (auth.uid() = user_id::uuid);

CREATE POLICY "Users can update their own courses"
ON courses FOR UPDATE
USING (auth.uid() = user_id::uuid);

CREATE POLICY "Users can delete their own courses"
ON courses FOR DELETE
USING (auth.uid() = user_id::uuid);

-- Progress tables stay owner-only — each tester's progress on any course
-- remains private to them.
