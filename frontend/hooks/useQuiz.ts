import { useState, useCallback } from 'react';
import { QuizAnswer, QuizState } from '@/types/quiz';
import { updateQuizProgress } from '@/services/progressService';

export function useQuiz() {
  const [quizAnswers, setQuizAnswers] = useState<{ [key: string]: string }>({});
  const [quizSubmitted, setQuizSubmitted] = useState<{ [key: string]: boolean }>({});
  const [quizCompleted, setQuizCompleted] = useState<{ [key: string]: boolean }>({});

  const getQuizKey = (sectionIdx: number, subsectionIdx: number) => {
    return `${sectionIdx}-${subsectionIdx}`;
  };

  const resetQuiz = useCallback((sectionIdx?: number, subsectionIdx?: number) => {
    if (sectionIdx !== undefined && subsectionIdx !== undefined) {
      const key = getQuizKey(sectionIdx, subsectionIdx);
      setQuizAnswers(prev => ({ ...prev, [key]: '' }));
      setQuizSubmitted(prev => ({ ...prev, [key]: false }));
      setQuizCompleted(prev => ({ ...prev, [key]: false }));
    } else {
      setQuizAnswers({});
      setQuizSubmitted({});
      setQuizCompleted({});
    }
  }, []);

  const updateQuizAnswer = useCallback((sectionIdx: number, subsectionIdx: number, answer: string) => {
    const key = getQuizKey(sectionIdx, subsectionIdx);
    setQuizAnswers(prev => ({ ...prev, [key]: answer }));
  }, []);

  const submitQuiz = useCallback(async (
    userId: string,
    courseId: string,
    sectionIdx: number,
    subsectionIdx: number,
    quizResults: any[]
  ) => {
    const key = getQuizKey(sectionIdx, subsectionIdx);
    
    try {
      await updateQuizProgress(userId, courseId, sectionIdx, subsectionIdx, quizResults);
      setQuizSubmitted(prev => ({ ...prev, [key]: true }));
      setQuizCompleted(prev => ({ ...prev, [key]: true }));
      return true;
    } catch (error) {
      console.error('Failed to submit quiz:', error);
      return false;
    }
  }, []);

  const isQuizSubmitted = useCallback((sectionIdx: number, subsectionIdx: number) => {
    const key = getQuizKey(sectionIdx, subsectionIdx);
    return quizSubmitted[key] || false;
  }, [quizSubmitted]);

  const isQuizCompleted = useCallback((sectionIdx: number, subsectionIdx: number) => {
    const key = getQuizKey(sectionIdx, subsectionIdx);
    return quizCompleted[key] || false;
  }, [quizCompleted]);

  const getQuizAnswers = useCallback((sectionIdx: number, subsectionIdx: number) => {
    const key = getQuizKey(sectionIdx, subsectionIdx);
    return quizAnswers[key] || {};
  }, [quizAnswers]);

  return {
    quizAnswers,
    quizSubmitted,
    quizCompleted,
    resetQuiz,
    updateQuizAnswer,
    submitQuiz,
    isQuizSubmitted,
    isQuizCompleted,
    getQuizAnswers
  };
}