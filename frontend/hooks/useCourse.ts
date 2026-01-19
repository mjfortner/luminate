import { useState, useEffect, useCallback } from 'react';
import { Course, CourseData } from '@/types/course';
import { getCourses, getCourse } from '@/services/courseService';

export function useCourses() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCourses = async () => {
    try {
      setLoading(true);
      setError(null);
      const response = await getCourses();
      // Sort courses by creation date, most recent first
      const sortedCourses = response.courses.sort((a, b) => {
        const dateA = new Date(a.created_at || 0);
        const dateB = new Date(b.created_at || 0);
        return dateB.getTime() - dateA.getTime();
      });
      setCourses(sortedCourses);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch courses');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchCourses();
  }, []); // Remove dependency on fetchCourses to prevent infinite loop

  const refetch = useCallback(() => {
    fetchCourses();
  }, []); // Memoize refetch function

  return { courses, loading, error, refetch };
}

export function useCourse(courseId: string | null) {
  const [course, setCourse] = useState<Course | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!courseId) {
      setCourse(null);
      return;
    }

    async function fetchCourse(id: string) {
      try {
        setLoading(true);
        setError(null);
        const response = await getCourse(id);
        setCourse(response.course_data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to fetch course');
        setCourse(null);
      } finally {
        setLoading(false);
      }
    }

    fetchCourse(courseId);
  }, [courseId]);

  return { course, loading, error };
}