// Original course data interfaces from the monolithic file
export interface CourseData {
  course_title: string;
  sections: Array<{
    title: string;
    summary?: string;
    subsections: Array<{
      title: string;
      content: string;
      // Enhanced metadata from architect
      suggested_content_type?: string;
      enhancement_suggestions?: Array<{
        type: string;
        description: string;
      }>;
      quiz?: Array<{
        question: string;
        options: string[];
        answer: string;
        explanations: { [key: string]: string };
      }>;
      flashcards: Array<{
        term: string;
        definition: string;
      }>;
    }>;
    quiz?: Array<{
      question: string;
      options: string[];
      answer: string;
      explanation: string;
    }>;
  }>;
}

export interface SavedCourse {
  id: string;
  title: string;
  created_at: string;
  sections_count: number;
  subsections_count: number;
}