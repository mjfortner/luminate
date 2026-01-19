export interface QuizQuestion {
  question: string;
  options: string[];
  answer: string;
  explanations: Record<string, string>;
}

export interface QuizAnswer {
  questionIndex: number;
  selectedAnswer: string;
  isCorrect: boolean;
}

export interface QuizState {
  currentQuestion: number;
  answers: QuizAnswer[];
  isCompleted: boolean;
  score: number;
  showResults: boolean;
}