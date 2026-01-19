// Utility functions for API calls extracted from original file
export const loadSavedCourses = async () => {
  try {
    const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/courses`);
    if (response.ok) {
      const data = await response.json();
      return data.courses || [];
    } else {
      console.warn(`Failed to load saved courses: ${response.status} ${response.statusText}`);
      return [];
    }
  } catch (err) {
    console.error('Failed to load saved courses:', err);
    return [];
  }
};

export const deleteCourse = async (courseId: string) => {
  try {
    const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/courses/${courseId}`, {
      method: 'DELETE',
    });
    
    if (!response.ok) {
      throw new Error(`Failed to delete course: ${response.status} ${response.statusText}`);
    }
    
    return true;
  } catch (err) {
    console.error(`Failed to delete course ${courseId}:`, err);
    throw err;
  }
};

export const loadCourseById = async (courseId: string) => {
  try {
    const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/courses/${courseId}`);
    if (response.ok) {
      const data = await response.json();
      return data.course.data;
    } else {
      console.warn(`Failed to load course: ${response.status} ${response.statusText}`);
      return null;
    }
  } catch (err) {
    console.error('Failed to load course:', err);
    return null;
  }
};

export const loadCourseProgress = async (courseId: string) => {
  if (!courseId) {
    console.warn('loadCourseProgress called with null/undefined courseId');
    return null;
  }
  
  try {
    console.log(`Loading course progress for course: ${courseId}`);
    const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/courses/${courseId}/progress`);
    
    if (response.ok) {
      const progress = await response.json();
      console.log('Loaded course progress:', progress);
      return progress;
    } else {
      console.warn(`Failed to load course progress: ${response.status} ${response.statusText}`);
      return null;
    }
  } catch (err) {
    console.error('Failed to load course progress:', err);
    console.error('Error details:', {
      courseId,
      error: err instanceof Error ? err.message : String(err)
    });
    return null;
  }
};

export const loadSubsectionProgress = async (courseId: string, sectionIdx: number, subsectionIdx: number) => {
  if (!courseId) {
    console.warn('loadSubsectionProgress called with null/undefined courseId');
    return null;
  }
  
  try {
    console.log(`Loading subsection progress for course: ${courseId}, section: ${sectionIdx}, subsection: ${subsectionIdx}`);
    const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/courses/${courseId}/sections/${sectionIdx}/subsections/${subsectionIdx}/progress`);
    
    if (response.ok) {
      const progress = await response.json();
      console.log('Loaded subsection progress:', progress);
      return progress;
    } else {
      console.warn(`Failed to load subsection progress: ${response.status} ${response.statusText}`);
      return null;
    }
  } catch (err) {
    console.error('Failed to load subsection progress:', err);
    console.error('Error details:', {
      courseId,
      sectionIdx,
      subsectionIdx,
      error: err instanceof Error ? err.message : String(err)
    });
    return null;
  }
};

export const initializeCourseGeneration = async () => {
  const apiUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
  const response = await fetch(`${apiUrl}/api/generate-course/init-progress`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    throw new Error('Failed to initialize course generation');
  }

  return await response.json();
};

export const generateCourse = async (formData: FormData) => {
  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/generate-course`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.detail || 'Failed to generate course');
  }

  return await response.json();
};

export const submitQuizResults = async (
  currentCourseId: string,
  selectedSectionIdx: number,
  selectedSubsectionIdx: number,
  quizResults: any[]
) => {
  const requestBody = {
    user_id: 'default-user',
    quiz_results: quizResults
  };

  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/courses/${currentCourseId}/sections/${selectedSectionIdx}/subsections/${selectedSubsectionIdx}/quiz`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(requestBody),
  });

  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.detail || 'Failed to submit quiz results');
  }

  return await response.json();
};