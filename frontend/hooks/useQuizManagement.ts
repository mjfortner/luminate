'use client';

import { useState, useCallback } from 'react';
import * as api from '@/utils/api-utils';

export function useQuizManagement() {
  const [quizAnswers, setQuizAnswers] = useState<{[key: string]: string}>({});
  const [quizSubmitted, setQuizSubmitted] = useState<{[key: string]: boolean}>({});
  const [quizCompleted, setQuizCompleted] = useState<{[key: string]: boolean}>({});
  const [showIncompleteWarning, setShowIncompleteWarning] = useState(false);

  const getQuizKey = (sectionIdx: number, subsectionIdx: number, questionIndex: number) => {
    return `${sectionIdx}-${subsectionIdx}-${questionIndex}`;
  };

  const getSubsectionKey = (sectionIdx: number, subsectionIdx: number) => {
    return `${sectionIdx}-${subsectionIdx}`;
  };

  const handleQuizAnswer = useCallback((questionIndex: number, answer: string, sectionIdx: number, subsectionIdx: number) => {
    const quizKey = getQuizKey(sectionIdx, subsectionIdx, questionIndex);
    setQuizAnswers(prev => ({ ...prev, [quizKey]: answer }));
  }, []);

  const resetQuizForSubsection = useCallback((sectionIdx: number, subsectionIdx: number) => {
    const subsectionKey = getSubsectionKey(sectionIdx, subsectionIdx);
    
    // Clear answers for this subsection
    setQuizAnswers(prev => {
      const newAnswers = { ...prev };
      Object.keys(newAnswers).forEach(key => {
        if (key.startsWith(`${sectionIdx}-${subsectionIdx}-`)) {
          delete newAnswers[key];
        }
      });
      return newAnswers;
    });

    // Clear submission status
    setQuizSubmitted(prev => {
      const newSubmitted = { ...prev };
      Object.keys(newSubmitted).forEach(key => {
        if (key.startsWith(`${sectionIdx}-${subsectionIdx}-`)) {
          delete newSubmitted[key];
        }
      });
      return newSubmitted;
    });

    // Clear completion status
    setQuizCompleted(prev => ({
      ...prev,
      [subsectionKey]: false
    }));
  }, []);

  const restoreQuizState = useCallback((
    progress: any, 
    sectionIdx: number, 
    subsectionIdx: number
  ) => {
    if (progress.quiz_results && progress.quiz_results.length > 0) {
      const subsectionKey = getSubsectionKey(sectionIdx, subsectionIdx);
      const restoredAnswers: { [key: string]: string } = {};
      const restoredSubmitted: { [key: string]: boolean } = {};

      progress.quiz_results.forEach((result: any) => {
        const quizKey = getQuizKey(sectionIdx, subsectionIdx, result.question_index);
        restoredAnswers[quizKey] = result.selected_answer;
        restoredSubmitted[quizKey] = true;
      });

      setQuizAnswers(prev => ({ ...prev, ...restoredAnswers }));
      setQuizSubmitted(prev => ({ ...prev, ...restoredSubmitted }));

      // Mark quiz as completed if there are results
      setQuizCompleted(prev => ({
        ...prev,
        [subsectionKey]: true
      }));

      console.log('Restored quiz state:', { restoredAnswers, restoredSubmitted, completed: true });
    } else {
      // If there are no quiz results, ensure the quiz is not marked as completed
      const subsectionKey = getSubsectionKey(sectionIdx, subsectionIdx);
      setQuizCompleted(prev => ({
        ...prev,
        [subsectionKey]: false
      }));
    }
  }, []);

  const submitQuiz = useCallback(async (
    currentCourseId: string,
    selectedSectionIdx: number,
    selectedSubsectionIdx: number,
    currentQuiz: any[]
  ) => {
    const subsectionKey = getSubsectionKey(selectedSectionIdx, selectedSubsectionIdx);
    
    // Collect quiz results
    const quizResults = currentQuiz.map((question, index) => {
      const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, index);
      const selectedAnswer = quizAnswers[quizKey] || '';
      
      return {
        question_index: index,
        question: question.question,
        selected_answer: selectedAnswer,
        correct_answer: question.answer,
        is_correct: selectedAnswer === question.answer,
        explanation: selectedAnswer === question.answer 
          ? (question.explanations && question.explanations[selectedAnswer]) || 'Correct!'
          : (question.explanations && question.explanations[question.answer]) || `The correct answer is: ${question.answer}`
      };
    });

    try {
      const response = await api.submitQuizResults(
        currentCourseId,
        selectedSectionIdx,
        selectedSubsectionIdx,
        quizResults
      );

      console.log('Quiz submitted successfully:', response);

      // Mark all questions as submitted
      const newSubmitted: { [key: string]: boolean } = {};
      currentQuiz.forEach((_, index) => {
        const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, index);
        newSubmitted[quizKey] = true;
      });
      
      setQuizSubmitted(prev => ({ ...prev, ...newSubmitted }));
      setQuizCompleted(prev => ({ ...prev, [subsectionKey]: true }));
      setShowIncompleteWarning(false);

      return { success: true, results: quizResults };
    } catch (error) {
      console.error('Failed to submit quiz:', error);
      return { success: false, error };
    }
  }, [quizAnswers]);

  return {
    quizAnswers,
    quizSubmitted,
    quizCompleted,
    showIncompleteWarning,
    setShowIncompleteWarning,
    handleQuizAnswer,
    resetQuizForSubsection,
    restoreQuizState,
    submitQuiz,
    getQuizKey,
    getSubsectionKey
  };
}