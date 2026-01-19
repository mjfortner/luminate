'use client';

import { CourseData } from '@/types/course';
import { UserProgress } from '@/types/progress';

interface SectionNavigationProps {
  courseData: CourseData;
  selectedSectionIdx: number | null;
  selectedSubsectionIdx: number | null;
  onSectionSelect: (sectionIdx: number, subsectionIdx: number) => void;
  progress?: UserProgress;
}

export default function SectionNavigation({
  courseData,
  selectedSectionIdx,
  selectedSubsectionIdx,
  onSectionSelect,
  progress
}: SectionNavigationProps) {
  
  const getCompetencyColor = (score: number) => {
    if (score >= 80) return 'text-green-600 bg-green-100';
    if (score >= 60) return 'text-yellow-600 bg-yellow-100';
    if (score > 0) return 'text-red-600 bg-red-100';
    return 'text-gray-500 bg-gray-100';
  };

  const getSubsectionProgress = (sectionIdx: number, subsectionIdx: number) => {
    if (!progress) return null;
    const sectionProgress = progress.sections[sectionIdx.toString()];
    if (!sectionProgress) return null;
    return sectionProgress.subsections[subsectionIdx.toString()];
  };

  return (
    <div className="space-y-4">
      {courseData.sections.map((section, sectionIdx) => (
        <div key={sectionIdx} className="border border-gray-200 rounded-lg overflow-hidden">
          {/* Section Header */}
          <div className="bg-gray-50 px-4 py-3 border-b border-gray-200">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-medium text-gray-900">
                Section {sectionIdx + 1}: {section.title}
              </h3>
              {progress?.sections[sectionIdx.toString()] && (
                <div className="flex items-center space-x-2">
                  <span className={`
                    px-2 py-1 text-xs font-medium rounded-full
                    ${getCompetencyColor(progress.sections[sectionIdx.toString()].competency_score)}
                  `}>
                    {Math.round(progress.sections[sectionIdx.toString()].competency_score)}%
                  </span>
                </div>
              )}
            </div>
            {section.section_goal && (
              <p className="text-xs text-gray-600 mt-1">{section.section_goal}</p>
            )}
          </div>

          {/* Subsections */}
          <div className="bg-white">
            {section.subsections.map((subsection, subsectionIdx) => {
              const isSelected = selectedSectionIdx === sectionIdx && selectedSubsectionIdx === subsectionIdx;
              const subsectionProgress = getSubsectionProgress(sectionIdx, subsectionIdx);
              const hasQuiz = subsection.quiz && subsection.quiz.length > 0;
              const hasFlashcards = subsection.flashcards && subsection.flashcards.length > 0;
              
              return (
                <button
                  key={subsectionIdx}
                  onClick={() => onSectionSelect(sectionIdx, subsectionIdx)}
                  className={`
                    w-full text-left px-4 py-3 border-b border-gray-100 last:border-b-0 
                    hover:bg-gray-50 transition-colors duration-150
                    ${isSelected ? 'bg-blue-50 border-l-4 border-l-blue-500' : ''}
                  `}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center space-x-2">
                        <span className={`
                          text-sm font-medium
                          ${isSelected ? 'text-blue-900' : 'text-gray-900'}
                        `}>
                          {sectionIdx + 1}.{subsectionIdx + 1} {subsection.title}
                        </span>
                        
                        {/* Content Type Badge */}
                        {subsection.suggested_content_type && (
                          <span className="px-2 py-1 text-xs bg-gray-100 text-gray-600 rounded-full">
                            {subsection.suggested_content_type}
                          </span>
                        )}
                      </div>
                      
                      {/* Guidelines */}
                      {subsection.guidelines && (
                        <p className={`
                          text-xs mt-1 truncate
                          ${isSelected ? 'text-blue-700' : 'text-gray-600'}
                        `}>
                          {subsection.guidelines}
                        </p>
                      )}
                    </div>

                    <div className="flex items-center space-x-2 ml-3">
                      {/* Activity Indicators */}
                      <div className="flex space-x-1">
                        {hasQuiz && (
                          <span title="Has Quiz" className="text-blue-500">
                            🧠
                          </span>
                        )}
                        {hasFlashcards && (
                          <span title="Has Flashcards" className="text-purple-500">
                            🗃️
                          </span>
                        )}
                      </div>

                      {/* Progress Score */}
                      {subsectionProgress && (
                        <span className={`
                          px-2 py-1 text-xs font-medium rounded-full
                          ${getCompetencyColor(subsectionProgress.competency_score)}
                        `}>
                          {Math.round(subsectionProgress.competency_score)}%
                        </span>
                      )}

                      {/* Completion Indicator */}
                      {subsectionProgress?.quiz_results && subsectionProgress.quiz_results.length > 0 && (
                        <span className="text-green-500" title="Completed">
                          ✓
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}