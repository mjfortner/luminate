export interface QuizResult {
  question: string;
  selected_answer: string;
  correct_answer: string;
  is_correct: boolean;
  explanation: string;
}

export interface SubsectionProgress {
  quiz_results: QuizResult[];
  competency_score: number;
  last_updated: string | null;
}

export interface SectionProgress {
  subsections: Record<string, SubsectionProgress>;
  competency_score: number;
}

export interface UserProgress {
  sections: Record<string, SectionProgress>;
  competency_score: number;
  last_updated: string | null;
}

export interface ProgressUpdate {
  percent: number;
  phase: string;
  error?: string;
}