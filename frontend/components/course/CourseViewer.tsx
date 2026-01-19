'use client';

import { useState, useEffect } from 'react';
import { CourseData, SubsectionContent } from '@/types/course';
import EnhancedContentRenderer from '../content/EnhancedContentRenderer';
import QuizInterface from '../quiz/QuizInterface';
import FlashcardViewer from '../quiz/FlashcardViewer';
import { exportCourseToPDF } from '@/utils/pdfExport';

interface CourseViewerProps {
  courseData: CourseData;
  courseId: string;
  selectedSectionIdx: number;
  selectedSubsectionIdx: number;
  onQuizComplete: (results: any[]) => void;
  quizAnswers?: { [key: string]: string };
  quizSubmitted?: boolean;
  quizCompleted?: boolean;
  onBackToCourseOverview?: () => void;
  onNext?: () => void;
  onPrevious?: () => void;
  hasNext?: boolean;
  hasPrevious?: boolean;
  onNavigateToSubsection?: (sectionIdx: number, subsectionIdx: number) => void;
  subsectionProgress?: any;
}

type ModuleView = 'notes' | 'quiz' | 'flashcards';

export default function CourseViewer({
  courseData,
  courseId,
  selectedSectionIdx,
  selectedSubsectionIdx,
  onQuizComplete,
  quizAnswers = {},
  quizSubmitted = false,
  quizCompleted = false,
  onBackToCourseOverview,
  onNext,
  onPrevious,
  hasNext = false,
  hasPrevious = false,
  onNavigateToSubsection,
  subsectionProgress: propSubsectionProgress
}: CourseViewerProps) {
  const [moduleView, setModuleView] = useState<ModuleView>('notes');
  const [subsectionProgress, setSubsectionProgress] = useState<any>(null);

  const currentSection = courseData.sections[selectedSectionIdx];
  const currentSubsection = currentSection?.subsections[selectedSubsectionIdx];

  // Use prop progress if available, otherwise load from API
  useEffect(() => {
    if (propSubsectionProgress) {
      setSubsectionProgress(propSubsectionProgress);
    } else {
      const loadSubsectionProgress = async () => {
        try {
          const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/courses/${courseId}/sections/${selectedSectionIdx}/subsections/${selectedSubsectionIdx}/progress`);
          
          if (response.ok) {
            const progress = await response.json();
            setSubsectionProgress(progress);
          }
        } catch (err) {
          console.error('Failed to load subsection progress in CourseViewer:', err);
        }
      };

      if (courseId && selectedSectionIdx !== null && selectedSubsectionIdx !== null) {
        loadSubsectionProgress();
      }
    }
  }, [courseId, selectedSectionIdx, selectedSubsectionIdx, propSubsectionProgress]);

  if (!currentSection || !currentSubsection) {
    return (
      <div className="text-center py-8">
        <p className="text-gray-500">Please select a section to view content.</p>
      </div>
    );
  }

  const hasQuiz = currentSubsection.quiz && currentSubsection.quiz.length > 0;
  const hasFlashcards = currentSubsection.flashcards && currentSubsection.flashcards.length > 0;

  return (
    <div className="flex w-full min-h-screen bg-gray-50">
      {/* Khan Academy-style sidebar */}
      <aside className="w-80 min-h-screen bg-white border-r border-gray-200 shadow-sm sticky top-0 overflow-y-auto">
        <div className="p-6 border-b border-gray-100">
          <div className="flex items-center justify-between">
            {onBackToCourseOverview && (
              <button 
                onClick={onBackToCourseOverview}
                className="flex items-center gap-2 text-blue-600 hover:text-blue-700 text-sm font-medium transition-colors"
              >
                <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                  <path fillRule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clipRule="evenodd" />
                </svg>
                Back to Dashboard
              </button>
            )}
            <button
              onClick={() => exportCourseToPDF(courseData)}
              className="flex items-center gap-2 px-3 py-1.5 text-sm bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-md transition-colors"
            >
              <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M6 2a2 2 0 00-2 2v12a2 2 0 002 2h8a2 2 0 002-2V7.414A2 2 0 0015.414 6L12 2.586A2 2 0 0010.586 2H6zm5 6a1 1 0 10-2 0v3.586l-1.293-1.293a1 1 0 10-1.414 1.414l3 3a1 1 0 001.414 0l3-3a1 1 0 00-1.414-1.414L11 11.586V8z" clipRule="evenodd" />
              </svg>
              Export PDF
            </button>
          </div>
          <h3 className="text-lg font-bold mt-4 text-gray-900">Course Content</h3>
        </div>
        
        <nav className="p-4">
          <div className="space-y-2">
            {courseData.sections.map((section, idx) => (
              <div key={idx} className="space-y-1">
                <button
                  onClick={() => onNavigateToSubsection?.(idx, 0)}
                  className={`w-full text-left px-3 py-2 rounded-lg transition-all duration-200 ${
                    idx === selectedSectionIdx 
                      ? 'bg-blue-50 text-blue-700 font-semibold border border-blue-200' 
                      : 'text-gray-700 hover:bg-gray-50 hover:text-gray-900'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium">{section.title}</span>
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
                    {section.subsections.map((subsection, subIdx) => (
                      <button
                        key={subIdx}
                        onClick={() => onNavigateToSubsection?.(idx, subIdx)}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-all duration-200 ${
                          subIdx === selectedSubsectionIdx
                            ? 'bg-blue-100 text-blue-800 font-medium'
                            : 'text-gray-600 hover:bg-gray-50 hover:text-gray-800'
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          <div className={`w-2 h-2 rounded-full ${
                            subIdx === selectedSubsectionIdx ? 'bg-blue-600' : 'bg-gray-300'
                          }`}></div>
                          {subsection.title}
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

      {/* Main Content */}
      <main className="flex-1 p-8">
        <div className="max-w-5xl mx-auto">
          {/* Khan Academy-style header */}
          <div className="mb-8">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 bg-blue-100 rounded-full flex items-center justify-center">
                <svg className="w-6 h-6 text-blue-600" fill="currentColor" viewBox="0 0 20 20">
                  <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                </svg>
              </div>
              <div>
                <h1 className="text-2xl font-bold text-gray-900">
                  {currentSection.title}
                </h1>
                <p className="text-gray-600 text-sm">
                  Lesson {selectedSectionIdx + 1}.{selectedSubsectionIdx + 1} • {currentSubsection.title}
                </p>
              </div>
            </div>
            
            {/* Progress indicator */}
            <div className="w-full bg-gray-200 rounded-full h-2 mb-4">
              <div 
                className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                style={{ 
                  width: `${((selectedSectionIdx * 100) + ((selectedSubsectionIdx + 1) / currentSection.subsections.length) * 100) / courseData.sections.length}%` 
                }}
              ></div>
            </div>
          </div>

          {/* Khan Academy-style navigation tabs */}
          <div className="flex gap-1 mb-8 bg-gray-100 p-1 rounded-lg">
            <button
              onClick={() => setModuleView('notes')}
              className={`flex items-center gap-2 px-4 py-2 rounded-md font-medium transition-all duration-200 ${
                moduleView === 'notes'
                  ? 'bg-white text-blue-600 shadow-sm'
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'
              }`}
            >
              <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 7.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4zm2 6a1 1 0 011-1h6a1 1 0 110 2H7a1 1 0 01-1-1zm1 3a1 1 0 100 2h6a1 1 0 100-2H7z" clipRule="evenodd" />
              </svg>
              Notes
            </button>
            {hasQuiz && (
              <button
                onClick={() => setModuleView('quiz')}
                className={`flex items-center gap-2 px-4 py-2 rounded-md font-medium transition-all duration-200 ${
                  moduleView === 'quiz'
                    ? 'bg-white text-blue-600 shadow-sm'
                    : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'
                }`}
              >
                <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                  <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clipRule="evenodd" />
                </svg>
                Quiz
              </button>
            )}
            {hasFlashcards && (
              <button
                onClick={() => setModuleView('flashcards')}
                className={`flex items-center gap-2 px-4 py-2 rounded-md font-medium transition-all duration-200 ${
                  moduleView === 'flashcards'
                    ? 'bg-white text-blue-600 shadow-sm'
                    : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'
                }`}
              >
                <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                  <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                </svg>
                Flashcards
              </button>
            )}
          </div>

          {/* Module Content */}
          <div className="mb-12">
            {moduleView === 'notes' && (
              <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
                {/* Khan Academy-style header */}
                <div className="bg-gradient-to-r from-blue-50 to-indigo-50 px-8 py-6 border-b border-gray-100">
                  <div className="flex items-center justify-between">
                    <div>
                      <h2 className="text-2xl font-bold text-gray-900 mb-2">Lesson Notes</h2>
                      <div className="flex items-center gap-4 text-sm text-gray-600">
                        <span className="flex items-center gap-1">
                          <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                            <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-12a1 1 0 10-2 0v4a1 1 0 00.293.707l2.828 2.829a1 1 0 101.415-1.415L11 9.586V6z" clipRule="evenodd" />
                          </svg>
                          Reading time: ~{Math.ceil((currentSubsection.content?.split(' ').length || 0) / 200)} min
                        </span>
                        <span className="flex items-center gap-1">
                          <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                            <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                          </svg>
                          {currentSubsection.content?.split(' ').length || 0} words
                        </span>
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center">
                        <svg className="w-5 h-5 text-blue-600" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 7.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4zm2 6a1 1 0 011-1h6a1 1 0 110 2H7a1 1 0 01-1-1zm1 3a1 1 0 100 2h6a1 1 0 100-2H7z" clipRule="evenodd" />
                        </svg>
                      </div>
                    </div>
                  </div>
                </div>
                
                {/* Enhanced Content area with dynamic rendering */}
                <div className="px-8 py-8">
                  <EnhancedContentRenderer
                    content={currentSubsection.content || '## Content\n\nNo content available for this section.'}
                    contentType={currentSubsection.suggested_content_type}
                    enhancements={currentSubsection.enhancement_suggestions}
                  />
                  
                  {/* Khan Academy-style call-to-action */}
                  <div className="mt-8 pt-6 border-t border-gray-100">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
                        <span className="text-sm text-gray-600">Lesson completed</span>
                      </div>
                      {hasQuiz && (
                        <button 
                          onClick={() => setModuleView('quiz')}
                          className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 transition-colors duration-200 shadow-sm"
                        >
                          <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                            <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clipRule="evenodd" />
                          </svg>
                          Practice with Quiz
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {moduleView === 'quiz' && (
              <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
                {/* Quiz header */}
                <div className="bg-gradient-to-r from-green-50 to-emerald-50 px-8 py-6 border-b border-gray-100">
                  <div className="flex items-center justify-between">
                    <div>
                      <h2 className="text-2xl font-bold text-gray-900 mb-2">Practice Quiz</h2>
                      <p className="text-gray-600 text-sm">
                        Test your understanding of this lesson
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 bg-green-100 rounded-full flex items-center justify-center">
                        <svg className="w-5 h-5 text-green-600" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clipRule="evenodd" />
                        </svg>
                      </div>
                    </div>
                  </div>
                </div>
                
                <div className="px-8 py-8">
                  {/* Competency Score Display */}
                  {subsectionProgress && (
                    <div className="mb-8 p-4 bg-blue-50 rounded-lg border border-blue-200">
                      <div className="flex items-center justify-between">
                        <div>
                          <h3 className="text-lg font-semibold text-blue-900 mb-1">Your Competency Score</h3>
                          <p className="text-sm text-blue-700">
                            {subsectionProgress.competency_score > 0 
                              ? `You scored ${subsectionProgress.competency_score.toFixed(1)}% on this lesson`
                              : "Complete the quiz to see your competency score"
                            }
                          </p>
                        </div>
                        <div className="text-right">
                          <div className="text-2xl font-bold text-blue-600">
                            {subsectionProgress.competency_score.toFixed(0)}%
                          </div>
                          <div className="text-xs text-blue-500">Competency</div>
                        </div>
                      </div>
                      {subsectionProgress.competency_score > 0 && (
                        <div className="mt-3 w-full bg-blue-200 rounded-full h-2">
                          <div 
                            className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                            style={{ width: `${Math.min(subsectionProgress.competency_score, 100)}%` }}
                          ></div>
                        </div>
                      )}
                    </div>
                  )}
                  
                  {hasQuiz && (
                    <QuizInterface
                      questions={currentSubsection.quiz!}
                      onQuizComplete={onQuizComplete}
                      initialAnswers={quizAnswers}
                      submitted={quizSubmitted}
                      completed={quizCompleted}
                    />
                  )}
                  
                  {!hasQuiz && (
                    <div className="text-center py-8">
                      <p className="text-gray-500">No quiz available for this section.</p>
                    </div>
                  )}
                </div>
              </div>
            )}

            {moduleView === 'flashcards' && (
              <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
                {/* Flashcards header */}
                <div className="bg-gradient-to-r from-purple-50 to-indigo-50 px-8 py-6 border-b border-gray-100">
                  <div className="flex items-center justify-between">
                    <div>
                      <h2 className="text-2xl font-bold text-gray-900 mb-2">Flashcards</h2>
                      <p className="text-gray-600 text-sm">
                        Review key terms and concepts
                      </p>
                    </div>
                    <div className="w-8 h-8 bg-purple-100 rounded-full flex items-center justify-center">
                      <svg className="w-5 h-5 text-purple-600" fill="currentColor" viewBox="0 0 20 20">
                        <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                      </svg>
                    </div>
                  </div>
                </div>
                
                <div className="px-8 py-8">
                  {hasFlashcards && (
                    <FlashcardViewer flashcards={currentSubsection.flashcards!} />
                  )}
                  
                  {!hasFlashcards && (
                    <div className="text-center py-8">
                      <p className="text-gray-500">No flashcards available for this section.</p>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Khan Academy-style navigation */}
          <div className="flex justify-between items-center mt-12 pt-8 border-t border-gray-200">
            <button
              onClick={onPrevious}
              disabled={!hasPrevious}
              className="flex items-center gap-2 px-6 py-3 bg-white text-gray-700 rounded-lg border border-gray-300 hover:bg-gray-50 hover:border-gray-400 disabled:bg-gray-100 disabled:text-gray-400 disabled:border-gray-200 disabled:cursor-not-allowed transition-all duration-200 shadow-sm"
            >
              <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M12.707 5.293a1 1 0 010 1.414L9.414 10l3.293 3.293a1 1 0 01-1.414 1.414l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 0z" clipRule="evenodd" />
              </svg>
              Previous
            </button>
            
            <div className="flex items-center gap-4">
              <span className="text-sm text-gray-500">
                Lesson {selectedSectionIdx + 1}.{selectedSubsectionIdx + 1} of {courseData.sections.length}
              </span>
              <div className="flex items-center gap-1">
                {courseData.sections.map((_, idx) => (
                  <div
                    key={idx}
                    className={`w-2 h-2 rounded-full ${
                      idx <= selectedSectionIdx ? 'bg-blue-600' : 'bg-gray-300'
                    }`}
                  ></div>
                ))}
              </div>
            </div>

            <button
              onClick={onNext}
              disabled={!hasNext}
              className="flex items-center gap-2 px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-300 disabled:text-gray-500 disabled:cursor-not-allowed transition-all duration-200 shadow-sm"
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