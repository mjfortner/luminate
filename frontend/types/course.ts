export interface QuizQuestion {
  question: string;
  options: string[];
  answer: string;
  explanations: Record<string, string>;
}

export interface Flashcard {
  term: string;
  definition: string;
}

export interface EnhancementSuggestion {
  type: string;
  description: string;
}

export interface SubsectionContent {
  title: string;
  guidelines: string;
  content: string;  // Made required since backend always provides it
  quiz?: QuizQuestion[];
  flashcards: Flashcard[];  // Made required since backend always provides it
  transitional_hook?: string;
  key_terms_for_retrieval?: string[];
  critical_questions_to_answer?: string[];
  suggested_content_type?: string;
  enhancement_suggestions?: EnhancementSuggestion[];
  assessment_prompts?: string[];
}

export interface CourseSection {
  title: string;
  subsections: SubsectionContent[];
  section_goal?: string;
  summary?: string;
  metadata?: Record<string, any>;
}

export interface CourseData {
  course_title: string;
  sections: CourseSection[];
}

export interface Course {
  id: string;
  title: string;
  created_at: string;
  sections_count: number;
  subsections_count: number;
  data: CourseData;
}

export interface SavedCourse {
  id: string;
  title: string;
  created_at: string;
  sections_count: number;
  subsections_count: number;
}