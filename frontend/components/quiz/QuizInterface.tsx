'use client';

import { useState, useEffect } from 'react';
import { QuizQuestion } from '@/types/quiz';
import { analytics } from '@/utils/analytics';

interface QuizInterfaceProps {
  questions: QuizQuestion[];
  onQuizComplete: (results: any[]) => void;
  initialAnswers?: { [key: string]: string };
  submitted?: boolean;
  completed?: boolean;
}

export default function QuizInterface({ 
  questions, 
  onQuizComplete, 
  initialAnswers = {},
  submitted = false,
  completed = false
}: QuizInterfaceProps) {
  const [answers, setAnswers] = useState<{ [key: string]: string }>(initialAnswers);
  const [showResults, setShowResults] = useState(completed);
  const [showIncompleteWarning, setShowIncompleteWarning] = useState(false);

  useEffect(() => {
    setAnswers(initialAnswers);
    setShowResults(completed);
  }, [initialAnswers, completed]);

  const handleQuizAnswer = (questionIndex: number, selectedAnswer: string) => {
    const quizKey = questionIndex.toString();
    setAnswers(prev => ({
      ...prev,
      [quizKey]: selectedAnswer
    }));
    setShowIncompleteWarning(false);
  };

  const handleQuizCompleteSubmit = () => {
    const unansweredQuestions: number[] = [];
    
    // Check for unanswered questions
    questions.forEach((_, idx) => {
      const quizKey = idx.toString();
      if (!answers[quizKey]) {
        unansweredQuestions.push(idx + 1); // 1-indexed for user display
      }
    });
    
    if (unansweredQuestions.length > 0) {
      setShowIncompleteWarning(true);
      return;
    }
    
    // All questions answered, proceed with submission
    submitQuizResults();
  };

  const forceSubmitQuiz = () => {
    setShowIncompleteWarning(false);
    submitQuizResults();
  };

  const resetQuiz = () => {
    setAnswers({});
    setShowResults(false);
    setShowIncompleteWarning(false);
  };

  const submitQuizResults = () => {
    const quizResults = questions.map((question, idx) => {
      const quizKey = idx.toString();
      const selectedAnswer = answers[quizKey] || '';
      const isCorrect = selectedAnswer && selectedAnswer === question.answer;
      
      return {
        question: question.question,
        selected_answer: selectedAnswer,
        correct_answer: question.answer,
        is_correct: isCorrect,
        explanation: question.explanations?.[selectedAnswer] || "No explanation available."
      };
    });

    // Track Quiz Completed event
    const correctAnswers = quizResults.filter(result => result.is_correct).length;
    const scorePercentage = Math.round((correctAnswers / quizResults.length) * 100);
    
    analytics.quizCompleted({
      score_percentage: scorePercentage,
      questions_answered: quizResults.length
    });

    setShowResults(true);
    onQuizComplete(quizResults);
  };

  if (questions.length === 0) {
    return (
      <div className="text-center py-8">
        <p className="text-gray-500">No quiz questions available for this section.</p>
      </div>
    );
  }

  const answeredCount = questions.filter((_, idx) => !!answers[idx.toString()]).length;

  return (
    <div>
      <div className="space-y-8">
        {questions.map((question: QuizQuestion, idx: number) => {
          const quizKey = idx.toString();
          const selectedAnswer = answers[quizKey];
          const isSubmitted = showResults;
          const isCorrect = selectedAnswer === question.answer;
          
          return (
            <div key={idx} className="border border-gray-200 rounded-xl p-6 bg-gray-50">
              <div className="flex items-center gap-3 mb-4">
                <div className="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center">
                  <span className="text-sm font-bold text-blue-600">{idx + 1}</span>
                </div>
                <h3 className="font-semibold text-gray-900 text-lg">
                  {question.question}
                </h3>
              </div>
              
              <div className="space-y-3 mb-6">
                {question.options.map((option: string, optionIdx: number) => {
                  const isSelected = selectedAnswer === option;
                  const isCorrectAnswer = option === question.answer;
                  let optionStyle = "bg-white border-gray-200 text-gray-700";
                  
                  if (isSubmitted) {
                    if (isSelected) {
                      if (isCorrectAnswer) {
                        // User selected this option and it's correct.
                        optionStyle = "bg-green-100 border-green-400 text-green-900 shadow-md";
                      } else {
                        // User selected this option and it's incorrect.
                        optionStyle = "bg-red-100 border-red-400 text-red-900 shadow-md";
                      }
                    } else if (isCorrectAnswer) {
                      // This is the correct answer, but user didn't select it.
                      // Style it to be noticeable but distinct from the user's selection.
                      optionStyle = "bg-green-50 border-green-300 text-green-800";
                    }
                  } else if (isSelected) {
                    // Before submission, highlight the selected answer.
                    optionStyle = "bg-blue-100 border-blue-400 text-blue-900 shadow-md";
                  }
                  
                  return (
                    <div key={optionIdx} className="space-y-2">
                      <button
                        onClick={() => !isSubmitted && handleQuizAnswer(idx, option)}
                        disabled={isSubmitted}
                        className={`w-full p-4 rounded-lg border-2 transition-all duration-200 text-left ${
                          isSubmitted ? 'cursor-default' : 'cursor-pointer hover:border-gray-300'
                        } ${optionStyle}`}
                      >
                        <div className="flex items-center gap-3">
                          <div className={`w-6 h-6 rounded-full border-2 flex items-center justify-center transition-all duration-200 ${
                            isSubmitted
                              ? isSelected
                                ? isCorrectAnswer
                                  ? 'bg-green-500 border-green-500' // Correct selection
                                  : 'bg-red-500 border-red-500'     // Incorrect selection
                                : isCorrectAnswer
                                  ? 'bg-green-500 border-green-500' // Correct answer (not selected)
                                  : 'border-gray-300'             // Incorrect answer (not selected)
                              : isSelected
                                ? 'bg-blue-500 border-blue-500'   // Selected before submission
                                : 'border-gray-300'             // Not selected before submission
                          }`}>
                            {isSubmitted && isCorrectAnswer && (
                              <svg className="w-3 h-3 text-white" fill="currentColor" viewBox="0 0 20 20">
                                <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                              </svg>
                            )}
                            {isSubmitted && isSelected && !isCorrectAnswer && (
                              <svg className="w-3 h-3 text-white" fill="currentColor" viewBox="0 0 20 20">
                                <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
                              </svg>
                            )}
                            {!isSubmitted && isSelected && (
                              <div className="w-3 h-3 bg-white rounded-full"></div>
                            )}
                          </div>
                          <span className="font-medium">
                            {option}
                          </span>
                          {isSubmitted && isSelected && isCorrectAnswer && (
                            <span className="ml-auto text-sm font-semibold text-green-700">Your Answer: Correct!</span>
                          )}
                          {isSubmitted && isSelected && !isCorrectAnswer && (
                            <span className="ml-auto text-sm font-semibold text-red-700">Your Answer: Incorrect</span>
                          )}
                          {isSubmitted && !isSelected && isCorrectAnswer && (
                            <span className="ml-auto text-sm font-semibold text-green-700">Correct Answer</span>
                          )}
                        </div>
                      </button>
                      {isSubmitted && question.explanations && question.explanations[option] && (
                        <div className={`p-3 rounded-lg text-sm ${
                          isCorrectAnswer 
                            ? 'bg-green-50 border border-green-200 text-green-800' 
                            : 'bg-gray-50 border border-gray-200 text-gray-700'
                        }`}>
                          <p className="leading-relaxed">
                            {question.explanations[option]}
                          </p>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
        
        {/* Quiz Submit Button */}
        {!showResults && (
          <div className="mt-8 p-6 bg-gray-50 rounded-lg border border-gray-200">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-semibold text-gray-900 mb-2">Submit Quiz</h3>
                <p className="text-sm text-gray-600">
                  Answered: {answeredCount} of {questions.length} questions
                </p>
              </div>
              <div className="flex items-center gap-3">
                <button
                  onClick={resetQuiz}
                  className="px-4 py-2 bg-white text-gray-700 rounded-lg border border-gray-300 hover:bg-gray-50 transition-colors duration-200 text-sm font-medium"
                >
                  Reset Quiz
                </button>
                <button
                  onClick={handleQuizCompleteSubmit}
                  className="px-6 py-3 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-colors duration-200 font-medium"
                >
                  Submit Quiz
                </button>
              </div>
            </div>
          </div>
        )}

        {showResults && (
          <div className="mt-8 p-6 bg-green-50 rounded-lg border border-green-200">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-semibold text-green-900 mb-2">Quiz Completed!</h3>
                <p className="text-sm text-green-700">
                  You can review your answers above or reset the quiz to try again.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={resetQuiz}
                  className="px-4 py-2 bg-white text-gray-700 rounded-lg border border-gray-300 hover:bg-gray-50 transition-colors duration-200 text-sm font-medium"
                >
                  Reset Quiz
                </button>
                <div className="w-8 h-8 bg-green-100 rounded-full flex items-center justify-center">
                  <svg className="w-5 h-5 text-green-600" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                  </svg>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Incomplete Quiz Warning Modal */}
      {showIncompleteWarning && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 max-w-md mx-4 shadow-xl">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-8 h-8 bg-yellow-100 rounded-full flex items-center justify-center">
                <svg className="w-5 h-5 text-yellow-600" fill="currentColor" viewBox="0 0 20 20">
                  <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                </svg>
              </div>
              <h3 className="text-lg font-semibold text-gray-900">Incomplete Quiz</h3>
            </div>
            <p className="text-gray-600 mb-6">
              You haven't answered all questions yet. Unanswered questions will be marked as incorrect if you proceed.
            </p>
            <div className="flex gap-3 justify-end">
              <button
                onClick={() => setShowIncompleteWarning(false)}
                className="px-4 py-2 text-gray-700 border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors duration-200"
              >
                Cancel
              </button>
              <button
                onClick={forceSubmitQuiz}
                className="px-4 py-2 bg-yellow-600 text-white rounded-lg hover:bg-yellow-700 transition-colors duration-200"
              >
                Submit Anyway
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}