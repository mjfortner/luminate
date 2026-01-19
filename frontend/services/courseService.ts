import { Course, CourseData } from '@/types/course';
import { apiRequest, apiUpload } from './api';

export interface CourseGenerationResponse {
  success: boolean;
  course_id: string;
  course_data: CourseData;
  execution_time: number;
  stats: {
    sections: number;
    subsections: number;
    total_chars: number;
  };
}

export interface InitProgressResponse {
  progress_id: string;
}

export async function initializeCourseGeneration(): Promise<InitProgressResponse> {
  return apiRequest<InitProgressResponse>('/api/generate-course/init-progress', {
    method: 'POST',
  });
}

export async function cancelCourseGeneration(progressId: string): Promise<{message: string}> {
  return apiRequest<{message: string}>(`/api/generate-course/cancel/${progressId}`, {
    method: 'POST',
  });
}

export async function generateCourse(
  files: FileList,
  progressId: string,
  userInstructions?: string
): Promise<CourseGenerationResponse> {
  const formData = new FormData();
  
  // Add files to form data
  for (let i = 0; i < files.length; i++) {
    formData.append('files', files[i]);
  }
  
  // Add progress ID
  formData.append('progress_id', progressId);
  
  // Add user instructions if provided
  if (userInstructions && userInstructions.trim()) {
    formData.append('user_instructions', userInstructions.trim());
  }

  return apiUpload<CourseGenerationResponse>('/api/generate-course', formData);
}

export async function getCourses(): Promise<{ courses: Course[] }> {
  return apiRequest<{ courses: Course[] }>('/api/courses');
}

export async function getCourse(courseId: string): Promise<{ course_data: Course }> {
  return apiRequest<{ course_data: Course }>(`/api/courses/${courseId}`);
}

export async function deleteCourse(courseId: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>(`/api/courses/${courseId}`, {
    method: 'DELETE',
  });
}

export async function renameCourse(courseId: string, title: string): Promise<{ message: string; title: string }> {
  return apiRequest<{ message: string; title: string }>(`/api/courses/${courseId}/rename`, {
    method: 'PUT',
    body: JSON.stringify({ title }),
  });
}