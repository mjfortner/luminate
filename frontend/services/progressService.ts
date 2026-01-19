import { UserProgress, SubsectionProgress, QuizResult, ProgressUpdate } from '@/types/progress';
import { apiRequest } from './api';

export async function getUserProgress(
  userId: string,
  courseId: string
): Promise<{ success: boolean; progress: UserProgress }> {
  return apiRequest<{ success: boolean; progress: UserProgress }>(
    `/api/user-progress/${userId}/${courseId}`
  );
}

export async function getUserSubsectionProgress(
  userId: string,
  courseId: string,
  sectionIdx: number,
  subsectionIdx: number
): Promise<{ success: boolean; progress: SubsectionProgress }> {
  return apiRequest<{ success: boolean; progress: SubsectionProgress }>(
    `/api/user-progress/${userId}/${courseId}/${sectionIdx}/${subsectionIdx}`
  );
}

export async function updateQuizProgress(
  userId: string,
  courseId: string,
  sectionIdx: number,
  subsectionIdx: number,
  quizResults: QuizResult[]
): Promise<{ success: boolean; message: string; progress: UserProgress }> {
  const formData = new FormData();
  formData.append('user_id', userId);
  formData.append('course_id', courseId);
  formData.append('section_idx', sectionIdx.toString());
  formData.append('subsection_idx', subsectionIdx.toString());
  formData.append('quiz_results', JSON.stringify(quizResults));

  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/quiz-progress`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    throw new Error(`Failed to update quiz progress: ${response.statusText}`);
  }

  return response.json();
}

export function createProgressEventSource(progressId: string): EventSource {
  return new EventSource(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/generate-course/progress/${progressId}`);
}