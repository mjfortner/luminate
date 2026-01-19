'use client';

import { CourseData } from '@/types/course';

interface CourseNavigationProps {
  courseData: CourseData;
  selectedSectionIdx: number | null;
  selectedSubsectionIdx: number | null;
  onNext: () => void;
  onPrevious: () => void;
  onDashboard: () => void;
}

export default function CourseNavigation({
  courseData,
  selectedSectionIdx,
  selectedSubsectionIdx,
  onNext,
  onPrevious,
  onDashboard
}: CourseNavigationProps) {
  
  const canGoNext = () => {
    if (selectedSectionIdx === null || selectedSubsectionIdx === null) return false;
    
    const currentSection = courseData.sections[selectedSectionIdx];
    
    // Can go to next subsection in current section
    if (selectedSubsectionIdx < currentSection.subsections.length - 1) {
      return true;
    }
    
    // Can go to first subsection of next section
    if (selectedSectionIdx < courseData.sections.length - 1) {
      return true;
    }
    
    return false;
  };

  const canGoPrevious = () => {
    if (selectedSectionIdx === null || selectedSubsectionIdx === null) return false;
    
    // Can go to previous subsection in current section
    if (selectedSubsectionIdx > 0) {
      return true;
    }
    
    // Can go to last subsection of previous section
    if (selectedSectionIdx > 0) {
      return true;
    }
    
    return false;
  };

  const getNextTitle = () => {
    if (!canGoNext() || selectedSectionIdx === null || selectedSubsectionIdx === null) return '';
    
    const currentSection = courseData.sections[selectedSectionIdx];
    
    if (selectedSubsectionIdx < currentSection.subsections.length - 1) {
      const nextSubsection = currentSection.subsections[selectedSubsectionIdx + 1];
      return nextSubsection.title;
    }
    
    if (selectedSectionIdx < courseData.sections.length - 1) {
      const nextSection = courseData.sections[selectedSectionIdx + 1];
      return nextSection.subsections[0]?.title || '';
    }
    
    return '';
  };

  const getPreviousTitle = () => {
    if (!canGoPrevious() || selectedSectionIdx === null || selectedSubsectionIdx === null) return '';
    
    if (selectedSubsectionIdx > 0) {
      const currentSection = courseData.sections[selectedSectionIdx];
      const prevSubsection = currentSection.subsections[selectedSubsectionIdx - 1];
      return prevSubsection.title;
    }
    
    if (selectedSectionIdx > 0) {
      const prevSection = courseData.sections[selectedSectionIdx - 1];
      const lastSubsection = prevSection.subsections[prevSection.subsections.length - 1];
      return lastSubsection?.title || '';
    }
    
    return '';
  };

  return (
    <div className="flex items-center justify-between py-4 border-t border-gray-200 bg-white">
      {/* Previous Button */}
      <div className="flex-1">
        {canGoPrevious() ? (
          <button
            onClick={onPrevious}
            className="group flex items-center text-sm font-medium text-gray-500 hover:text-gray-700 transition-colors"
          >
            <svg
              className="mr-2 h-4 w-4 group-hover:-translate-x-1 transition-transform"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
            <div className="text-left">
              <div className="text-xs text-gray-400">Previous</div>
              <div className="max-w-48 truncate">{getPreviousTitle()}</div>
            </div>
          </button>
        ) : (
          <button
            onClick={onDashboard}
            className="group flex items-center text-sm font-medium text-gray-500 hover:text-gray-700 transition-colors"
          >
            <svg
              className="mr-2 h-4 w-4"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2H5a2 2 0 00-2-2z" />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="m8 7 4-4 4 4" />
            </svg>
            <div className="text-left">
              <div className="text-xs text-gray-400">Back to</div>
              <div>Dashboard</div>
            </div>
          </button>
        )}
      </div>

      {/* Progress Indicator */}
      <div className="flex-shrink-0 px-4">
        {selectedSectionIdx !== null && selectedSubsectionIdx !== null && (
          <div className="text-center">
            <div className="text-xs text-gray-400">Progress</div>
            <div className="text-sm font-medium text-gray-700">
              {selectedSectionIdx + 1}.{selectedSubsectionIdx + 1} of{' '}
              {courseData.sections.length}.
              {courseData.sections.reduce((total, section) => total + section.subsections.length, 0)}
            </div>
          </div>
        )}
      </div>

      {/* Next Button */}
      <div className="flex-1 flex justify-end">
        {canGoNext() ? (
          <button
            onClick={onNext}
            className="group flex items-center text-sm font-medium text-gray-500 hover:text-gray-700 transition-colors"
          >
            <div className="text-right">
              <div className="text-xs text-gray-400">Next</div>
              <div className="max-w-48 truncate">{getNextTitle()}</div>
            </div>
            <svg
              className="ml-2 h-4 w-4 group-hover:translate-x-1 transition-transform"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
            </svg>
          </button>
        ) : (
          <div className="flex items-center text-sm font-medium text-green-600">
            <div className="text-right">
              <div className="text-xs text-green-400">Course</div>
              <div>Completed! 🎉</div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}