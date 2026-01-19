'use client';

import { CourseData } from '@/types/course-original';
import EnhancedContentRenderer from '@/components/content/EnhancedContentRenderer';
import { analytics } from '@/utils/analytics';
import { useEffect } from 'react';

interface ModulePageProps {
  courseData: CourseData;
  selectedSectionIdx: number;
  selectedSubsectionIdx: number;
  currentCourseId: string | null;
  moduleView: 'notes' | 'quiz' | 'flashcards';
  quizAnswers: {[key: string]: string};
  quizSubmitted: {[key: string]: boolean};
  quizCompleted: {[key: string]: boolean};
  showIncompleteWarning: boolean;
  courseProgress: any;
  subsectionProgress: any;
  onGoToDashboard: () => void;
  onGoToSection: (sectionIdx: number, subsectionIdx: number, courseId?: string) => void;
  onModuleViewChange: (view: 'notes' | 'quiz' | 'flashcards') => void;
  onGoToNextModule: () => void;
  onGoToPrevModule: () => void;
  onQuizAnswer: (questionIndex: number, selectedAnswer: string, sectionIdx: number, subsectionIdx: number) => void;
  onQuizCompleteSubmit: () => void;
  onResetQuiz: (sectionIdx: number, subsectionIdx: number) => void;
  onSetShowIncompleteWarning: (show: boolean) => void;
  hasNextModule: () => boolean;
  hasPrevModule: () => boolean;
  parseLessonContent: (content: string) => string;
  getCurrentQuiz: () => any[];
  getQuizKey: (sectionIdx: number, subsectionIdx: number, questionIndex: number) => string;
}

export default function ModulePage({
  courseData,
  selectedSectionIdx,
  selectedSubsectionIdx,
  currentCourseId,
  moduleView,
  quizAnswers,
  quizSubmitted,
  quizCompleted,
  showIncompleteWarning,
  courseProgress,
  subsectionProgress,
  onGoToDashboard,
  onGoToSection,
  onModuleViewChange,
  onGoToNextModule,
  onGoToPrevModule,
  onQuizAnswer,
  onQuizCompleteSubmit,
  onResetQuiz,
  onSetShowIncompleteWarning,
  hasNextModule,
  hasPrevModule,
  parseLessonContent,
  getCurrentQuiz,
  getQuizKey
}: ModulePageProps) {
  if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return null;
  
  const section = courseData.sections[selectedSectionIdx];
  const subsection = section.subsections[selectedSubsectionIdx];

  // Track module content views
  useEffect(() => {
    // Map moduleView to content type for analytics
    const contentTypeMap = {
      'notes': 'Summary' as const,
      'quiz': 'Quiz' as const,
      'flashcards': 'Flashcards' as const
    };

    analytics.moduleContentViewed({
      content_type: contentTypeMap[moduleView]
    });
  }, [moduleView]);

  // Wrapper function to track module view changes
  const handleModuleViewChange = (view: 'notes' | 'quiz' | 'flashcards') => {
    onModuleViewChange(view);
  };

  return (
    <div className="flex w-full min-h-screen bg-gray-50">
      {/* Khan Academy-style sidebar */}
      <aside className="w-80 min-h-screen bg-white border-r border-gray-200 shadow-sm sticky top-0 overflow-y-auto">
        <div className="p-6 border-b border-gray-100">
          <button 
            onClick={onGoToDashboard}
            className="flex items-center gap-2 text-blue-600 hover:text-blue-700 text-sm font-medium transition-colors"
          >
            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clipRule="evenodd" />
            </svg>
            Back to Dashboard
          </button>
          <h3 className="text-lg font-bold mt-4 text-gray-900">Course Content</h3>
        </div>
        
        <nav className="p-4">
          <div className="space-y-2">
            {courseData.sections.map((sec, idx) => (
              <div key={idx} className="space-y-1">
                <button
                  onClick={() => onGoToSection(idx, 0, currentCourseId || undefined)}
                  className={`w-full text-left px-3 py-2 rounded-lg transition-all duration-200 ${
                    idx === selectedSectionIdx 
                      ? 'bg-blue-50 text-blue-700 font-semibold border border-blue-200' 
                      : 'text-gray-700 hover:bg-gray-50 hover:text-gray-900'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium">{sec.title}</span>
                    {idx === selectedSectionIdx && (
                      <svg className="w-4 h-4 text-blue-600" fill="currentColor" viewBox="0 0 20 20">
                        <path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" />
                      </svg>
                    )}
                  </div>
                </button>
                
                {/* Show subsections for selected section */}
                {idx === selectedSectionIdx && (
                  <div className="ml-4 space-y-1">
                    {sec.subsections.map((subsec, subIdx) => (
                      <button
                        key={subIdx}
                        onClick={() => onGoToSection(idx, subIdx, currentCourseId || undefined)}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-all duration-200 ${
                          subIdx === selectedSubsectionIdx 
                            ? 'bg-blue-100 text-blue-800 font-medium border border-blue-300' 
                            : 'text-gray-600 hover:bg-gray-50 hover:text-gray-800'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span>{subsec.title}</span>
                          {subIdx === selectedSubsectionIdx && (
                            <div className="flex items-center gap-1">
                              <svg className="w-3 h-3 text-blue-600" fill="currentColor" viewBox="0 0 20 20">
                                <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                              </svg>
                            </div>
                          )}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </nav>
      </aside>

      {/* Main content area */}
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-4xl mx-auto p-8">
          {/* Header with course title and navigation */}
          <div className="mb-8">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h1 className="text-3xl font-bold text-gray-900 mb-2">{courseData.course_title}</h1>
                <div className="flex items-center text-sm text-gray-600">
                  <span>Section {selectedSectionIdx + 1}: {section.title}</span>
                  <svg className="w-4 h-4 mx-2" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" />
                  </svg>
                  <span>Lesson {selectedSubsectionIdx + 1}: {subsection.title}</span>
                </div>
              </div>

              {/* Progress indicator */}
              {subsectionProgress && (
                <div className="text-right">
                  <div className="text-sm text-gray-500 mb-1">Your Progress</div>
                  <div className="flex items-center gap-2">
                    <div className="w-20 bg-gray-200 rounded-full h-2">
                      <div 
                        className="bg-blue-600 h-2 rounded-full transition-all duration-300" 
                        style={{ width: `${subsectionProgress.competency_score || 0}%` }}
                      ></div>
                    </div>
                    <span className="text-sm font-medium text-gray-700">{Math.round(subsectionProgress.competency_score || 0)}%</span>
                  </div>
                </div>
              )}
            </div>

            {/* Module type tabs */}
            <div className="border-b border-gray-200">
              <nav className="-mb-px flex space-x-8">
                <button
                  onClick={() => handleModuleViewChange('notes')}
                  className={`py-2 px-1 border-b-2 font-medium text-sm transition-colors ${
                    moduleView === 'notes'
                      ? 'border-blue-500 text-blue-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
                >
                  📖 Notes
                </button>
                <button
                  onClick={() => handleModuleViewChange('quiz')}
                  className={`py-2 px-1 border-b-2 font-medium text-sm transition-colors ${
                    moduleView === 'quiz'
                      ? 'border-blue-500 text-blue-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
                >
                  🧠 Quiz
                </button>
                <button
                  onClick={() => handleModuleViewChange('flashcards')}
                  className={`py-2 px-1 border-b-2 font-medium text-sm transition-colors ${
                    moduleView === 'flashcards'
                      ? 'border-blue-500 text-blue-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
                >
                  🃏 Flashcards
                </button>
              </nav>
            </div>
          </div>

          {/* Module content */}
          {moduleView === 'notes' && (
            <div className="prose prose-lg max-w-none">
              <EnhancedContentRenderer 
                content={parseLessonContent(subsection.content)} 
                contentType={subsection.suggested_content_type}
                enhancements={subsection.enhancement_suggestions}
              />
            </div>
          )}

          {moduleView === 'quiz' && (
            <div className="space-y-6">
              {getCurrentQuiz().length > 0 ? (
                <>
                  <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                    <h2 className="text-xl font-bold text-blue-900 mb-2">📝 Knowledge Check</h2>
                    <p className="text-blue-700 text-sm">
                      Test your understanding of the material covered in this lesson. Answer all questions to see your results and track your progress.
                    </p>
                  </div>

                  {getCurrentQuiz().map((question, idx) => {
                    const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, idx);
                    const selectedAnswer = quizAnswers[quizKey];
                    const isSubmitted = quizSubmitted[quizKey];
                    const subsectionKey = `${selectedSectionIdx}-${selectedSubsectionIdx}`;
                    const isQuizCompleted = quizCompleted[subsectionKey];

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
                        
                        <div className="space-y-3 ml-11">
                          {question.options.map((option: string, optionIdx: number) => {
                            let optionStyle = 'border-gray-200 bg-white';
                            let iconColor = 'border-gray-300 bg-white';
                            let showIcon = false;
                            let iconContent = null;

                            if (isSubmitted && selectedAnswer === option) {
                              if (option === question.answer) {
                                optionStyle = 'border-green-500 bg-green-50';
                                iconColor = 'border-green-500 bg-green-500';
                                showIcon = true;
                                iconContent = <span className="text-white text-xs">✓</span>;
                              } else {
                                optionStyle = 'border-red-500 bg-red-50';
                                iconColor = 'border-red-500 bg-red-500';
                                showIcon = true;
                                iconContent = <span className="text-white text-xs">✗</span>;
                              }
                            } else if (isSubmitted && option === question.answer) {
                              optionStyle = 'border-green-500 bg-green-50';
                              iconColor = 'border-green-500 bg-green-500';
                              showIcon = true;
                              iconContent = <span className="text-white text-xs">✓</span>;
                            } else if (!isSubmitted && selectedAnswer === option) {
                              optionStyle = 'border-blue-500 bg-blue-50';
                              iconColor = 'border-blue-500 bg-blue-500';
                              showIcon = true;
                              iconContent = <div className="w-2 h-2 bg-white rounded-full"></div>;
                            }

                            return (
                              <div key={optionIdx} className="space-y-2">
                                <button
                                  onClick={() => !isSubmitted && onQuizAnswer(idx, option, selectedSectionIdx!, selectedSubsectionIdx!)}
                                  disabled={isSubmitted}
                                  className={`w-full p-4 rounded-lg border-2 transition-all duration-200 text-left ${
                                    isSubmitted ? 'cursor-default' : 'cursor-pointer hover:border-gray-300'
                                  } ${optionStyle}`}
                                >
                                  <div className="flex items-center gap-3">
                                    <div className={`w-6 h-6 rounded-full border-2 flex items-center justify-center transition-all duration-200 ${iconColor}`}>
                                      {showIcon && iconContent}
                                    </div>
                                    <span className="font-medium">{option}</span>
                                  </div>
                                </button>

                                {/* Show explanation after submission */}
                                {isSubmitted && selectedAnswer === option && (
                                  <div className="ml-9 p-3 rounded-lg bg-gray-100">
                                    <p className="text-sm text-gray-700">
                                      <strong>Explanation:</strong> {
                                        selectedAnswer === question.answer
                                          ? (question.explanations && question.explanations[selectedAnswer]) || 'Correct!'
                                          : (question.explanations && question.explanations[question.answer]) || `The correct answer is: ${question.answer}`
                                      }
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

                  {/* Submit button section */}
                  {!quizCompleted[`${selectedSectionIdx}-${selectedSubsectionIdx}`] ? (
                    <div className="mt-8 p-6 bg-gray-50 rounded-lg border border-gray-200">
                      <div className="flex items-center justify-between">
                        <div>
                          <h3 className="text-lg font-semibold text-gray-900 mb-2">Submit Quiz</h3>
                          <p className="text-sm text-gray-600">
                            Answered: {Object.keys(quizAnswers).filter(key => 
                              key.startsWith(`${selectedSectionIdx}-${selectedSubsectionIdx}-`) && quizAnswers[key]
                            ).length} of {getCurrentQuiz().length} questions
                          </p>
                        </div>
                        <button
                          onClick={onQuizCompleteSubmit}
                          className="px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors duration-200 font-medium"
                        >
                          Submit Quiz
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="mt-8 p-6 bg-green-50 rounded-lg border border-green-200">
                      <div className="flex items-center justify-between">
                        <div>
                          <h3 className="text-lg font-semibold text-green-900 mb-2">Quiz Completed!</h3>
                          <p className="text-sm text-green-700">
                            You can review your answers above or reset the quiz to try again.
                          </p>
                        </div>
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 bg-green-100 rounded-full flex items-center justify-center">
                            <svg className="w-5 h-5 text-green-600" fill="currentColor" viewBox="0 0 20 20">
                              <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                            </svg>
                          </div>
                          <button
                            onClick={() => selectedSectionIdx !== null && selectedSubsectionIdx !== null && onResetQuiz(selectedSectionIdx, selectedSubsectionIdx)}
                            className="px-4 py-2 bg-white text-gray-700 rounded-lg border border-gray-300 hover:bg-gray-50 transition-colors duration-200 text-sm font-medium"
                          >
                            Reset Quiz
                          </button>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Incomplete warning modal */}
                  {showIncompleteWarning && (
                    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
                      <div className="bg-white rounded-lg p-6 max-w-md w-full mx-4">
                        <div className="flex items-center gap-3 mb-4">
                          <div className="w-8 h-8 bg-yellow-100 rounded-full flex items-center justify-center">
                            <svg className="w-5 h-5 text-yellow-600" fill="currentColor" viewBox="0 0 20 20">
                              <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                            </svg>
                          </div>
                          <h3 className="text-lg font-semibold text-gray-900">Incomplete Quiz</h3>
                        </div>
                        <p className="text-gray-600 mb-6">
                          You haven't answered all questions yet. You can submit anyway, but unanswered questions will be marked as incorrect.
                        </p>
                        <div className="flex gap-3">
                          <button
                            onClick={() => onSetShowIncompleteWarning(false)}
                            className="flex-1 px-4 py-2 bg-gray-200 text-gray-800 rounded-lg hover:bg-gray-300 transition-colors duration-200"
                          >
                            Cancel
                          </button>
                          <button
                            onClick={() => onSetShowIncompleteWarning(false)}
                            className="px-4 py-2 bg-yellow-600 text-white rounded-lg hover:bg-yellow-700 transition-colors duration-200"
                          >
                            Submit Anyway
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <div className="text-center py-12">
                  <div className="text-6xl mb-4">🤔</div>
                  <h3 className="text-xl font-semibold text-gray-900 mb-2">No Quiz Available</h3>
                  <p className="text-gray-600">This lesson doesn't have a quiz yet.</p>
                </div>
              )}
            </div>
          )}

          {moduleView === 'flashcards' && (
            <div className="space-y-6">
              {subsection.flashcards && subsection.flashcards.length > 0 ? (
                <div className="space-y-4">
                  <div className="bg-purple-50 border border-purple-200 rounded-lg p-4">
                    <h2 className="text-xl font-bold text-purple-900 mb-2">🃏 Flashcards</h2>
                    <p className="text-purple-700 text-sm">
                      Review key concepts and terms from this lesson. Click on each card to reveal the answer.
                    </p>
                  </div>
                  
                  {subsection.flashcards.map((flashcard, idx) => (
                    <div key={idx} className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm hover:shadow-md transition-shadow">
                      <div className="mb-4">
                        <div className="flex items-center gap-2 mb-2">
                          <span className="bg-purple-100 text-purple-800 text-xs font-medium px-2 py-1 rounded">
                            Card {idx + 1}
                          </span>
                        </div>
                        <h3 className="text-lg font-semibold text-gray-900 mb-3">{flashcard.term}</h3>
                      </div>
                      <div className="border-t pt-4">
                        <p className="text-gray-700 leading-relaxed">{flashcard.definition}</p>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center py-12">
                  <div className="text-6xl mb-4">🃏</div>
                  <h3 className="text-xl font-semibold text-gray-900 mb-2">No Flashcards Available</h3>
                  <p className="text-gray-600">This lesson doesn't have flashcards yet.</p>
                </div>
              )}
            </div>
          )}

          {/* Navigation buttons */}
          <div className="flex justify-between items-center mt-12 pt-8 border-t border-gray-200">
            <button
              onClick={onGoToPrevModule}
              disabled={!hasPrevModule()}
              className={`flex items-center gap-2 px-6 py-3 rounded-lg font-medium transition-all duration-200 ${
                hasPrevModule()
                  ? 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                  : 'bg-gray-50 text-gray-400 cursor-not-allowed'
              }`}
            >
              <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M12.707 5.293a1 1 0 010 1.414L9.414 10l3.293 3.293a1 1 0 01-1.414 1.414l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 0z" clipRule="evenodd" />
              </svg>
              Previous
            </button>

            <div className="text-center">
              <div className="text-sm text-gray-500 mb-1">
                Lesson {selectedSubsectionIdx + 1} of {section.subsections.length}
              </div>
              <div className="w-32 bg-gray-200 rounded-full h-2">
                <div 
                  className="bg-blue-600 h-2 rounded-full transition-all duration-300" 
                  style={{ width: `${((selectedSubsectionIdx + 1) / section.subsections.length) * 100}%` }}
                ></div>
              </div>
            </div>

            <button
              onClick={onGoToNextModule}
              disabled={!hasNextModule()}
              className={`flex items-center gap-2 px-6 py-3 rounded-lg font-medium transition-all duration-200 ${
                hasNextModule()
                  ? 'bg-blue-600 text-white hover:bg-blue-700'
                  : 'bg-gray-50 text-gray-400 cursor-not-allowed'
              }`}
            >
              Next
              <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" />
              </svg>
            </button>
          </div>
        </div>
      </main>
    </div>
  );
}