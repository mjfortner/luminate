'use client'; // Required for useState

import { useState, useEffect, useRef, Suspense } from "react";
import { useRouter, useSearchParams } from 'next/navigation';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import FileUpload from '@/components/upload/FileUpload';
import { useFileUpload } from '@/hooks/useFileUpload';
import { CourseGenerationResponse, deleteCourse as deleteCourseAPI, renameCourse as renameCourseAPI } from '@/services/courseService';
import { apiRequest, ApiError } from '@/services/api';
import { CourseData, CourseSection, SubsectionContent, SavedCourse } from '@/types/course';
import FlashcardViewer from '@/components/quiz/FlashcardViewer';
import ProtectedRoute from '@/components/auth/ProtectedRoute';
import AuthHeader from '@/components/auth/AuthHeader';
import { createClient } from '@/lib/supabase/client';
import ProgressRecoveryNotification from '@/components/ui/ProgressRecoveryNotification';

// Enhanced Content Renderer Component
interface EnhancedContentRendererProps {
  content: string;
  contentType?: string;
  enhancements?: Array<{
    type: string;
    description: string;
  }>;
}

function EnhancedContentRenderer({ content, contentType, enhancements }: EnhancedContentRendererProps) {
  // Content type specific styling and enhancements
  const getContentTypeStyles = (type?: string) => {
    switch (type) {
      case 'Worked Example':
        return {
          containerClass: 'bg-green-50 border-l-4 border-green-500 rounded-r-lg',
          iconClass: 'text-green-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
          )
        };
      case 'Case Study Analysis':
        return {
          containerClass: 'bg-purple-50 border-l-4 border-purple-500 rounded-r-lg',
          iconClass: 'text-purple-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z"/>
            </svg>
          )
        };
      case 'Interactive Simulation':
        return {
          containerClass: 'bg-blue-50 border-l-4 border-blue-500 rounded-r-lg',
          iconClass: 'text-blue-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M11.49 3.17c-.38-1.56-2.6-1.56-2.98 0a1.532 1.532 0 01-2.286.948c-1.372-.836-2.942.734-2.106 2.106.54.886.061 2.042-.947 2.287-1.561.379-1.561 2.6 0 2.978a1.532 1.532 0 01.947 2.287c-.836 1.372.734 2.942 2.106 2.106a1.532 1.532 0 012.287.947c.379 1.561 2.6 1.561 2.978 0a1.533 1.533 0 012.287-.947c1.372.836 2.942-.734 2.106-2.106a1.533 1.533 0 01.947-2.287c1.561-.379 1.561-2.6 0-2.978a1.532 1.532 0 01-.947-2.287c.836-1.372-.734-2.942-2.106-2.106a1.532 1.532 0 01-2.287-.947zM10 13a3 3 0 100-6 3 3 0 000 6z" clipRule="evenodd"/>
            </svg>
          )
        };
      case 'Practical Workshop':
        return {
          containerClass: 'bg-orange-50 border-l-4 border-orange-500 rounded-r-lg',
          iconClass: 'text-orange-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M6 2a2 2 0 00-2 2v12a2 2 0 002 2h8a2 2 0 002-2V4a2 2 0 00-2-2H6zm1 2a1 1 0 000 2h6a1 1 0 100-2H7zm6 7a1 1 0 011 1v3a1 1 0 11-2 0v-3a1 1 0 011-1zm-3 3a1 1 0 100 2h.01a1 1 0 100-2H10zm-4 1a1 1 0 011-1h.01a1 1 0 110 2H7a1 1 0 01-1-1zm1-4a1 1 0 100 2h.01a1 1 0 100-2H7zm2 1a1 1 0 011-1h.01a1 1 0 110 2H10a1 1 0 01-1-1zm4-4a1 1 0 100 2h.01a1 1 0 100-2H13zM9 9a1 1 0 011-1h.01a1 1 0 110 2H10a1 1 0 01-1-1zM7 8a1 1 0 000 2h.01a1 1 0 000-2H7z" clipRule="evenodd"/>
            </svg>
          )
        };
      case 'Historical Context':
        return {
          containerClass: 'bg-amber-50 border-l-4 border-amber-500 rounded-r-lg',
          iconClass: 'text-amber-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-12a1 1 0 10-2 0v4a1 1 0 00.293.707l2.828 2.829a1 1 0 101.415-1.415L11 9.586V6z" clipRule="evenodd"/>
            </svg>
          )
        };
      case 'Comparative Analysis':
        return {
          containerClass: 'bg-teal-50 border-l-4 border-teal-500 rounded-r-lg',
          iconClass: 'text-teal-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M3 3a1 1 0 000 2v8a2 2 0 002 2h2.586l-1.293 1.293a1 1 0 101.414 1.414L10 15.414l2.293 2.293a1 1 0 001.414-1.414L12.414 15H15a2 2 0 002-2V5a1 1 0 100-2H3zm11.707 4.707a1 1 0 00-1.414-1.414L10 9.586 8.707 8.293a1 1 0 00-1.414 0l-2 2a1 1 0 101.414 1.414L8 10.414l1.293 1.293a1 1 0 001.414 0l4-4z" clipRule="evenodd"/>
            </svg>
          )
        };
      case 'Synthesis Integration':
        return {
          containerClass: 'bg-indigo-50 border-l-4 border-indigo-500 rounded-r-lg',
          iconClass: 'text-indigo-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M12.395 2.553a1 1 0 00-1.45-.385c-.345.23-.614.558-.822.88-.214.33-.403.713-.57 1.116-.334.804-.614 1.768-.84 2.734a31.365 31.365 0 00-.613 3.58 2.64 2.64 0 01-.945-1.067c-.328-.68-.398-1.534-.398-2.654A1 1 0 005.05 6.05 6.981 6.981 0 003 11a7 7 0 1011.95-4.95c-.592-.591-.98-.985-1.348-1.467-.363-.476-.724-1.063-1.207-2.03zM12.12 15.12A3 3 0 017 13s.879.5 2.5.5c0-1 .5-4 1.25-4.5.5 1 .786 1.293 1.371 1.879A2.99 2.99 0 0113 13a2.99 2.99 0 01-.879 2.121z" clipRule="evenodd"/>
            </svg>
          )
        };
      default:
        return {
          containerClass: 'bg-gray-50 border-l-4 border-gray-400 rounded-r-lg',
          iconClass: 'text-gray-600',
          iconSvg: (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 7.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4z" clipRule="evenodd"/>
            </svg>
          )
        };
    }
  };

  const contentStyles = getContentTypeStyles(contentType);

  return (
    <div className="space-y-6">
      {/* TODO: SPECIALIZED CONTENT COMPONENTS - NEAR FUTURE IMPLEMENTATION
          Current contentType: {contentType}
          TODO: Route to specialized components based on content type:
          - CaseStudyComponent for "Case Study Analysis" 
          - WorkedExampleComponent for "Worked Example"
          - ComparativeAnalysisComponent for "Comparative Analysis"
          - etc.
          Backend will need specialized agents to generate structured data for each type.
      */}

      {/* Enhanced Content */}
      <div className="prose prose-lg max-w-none">
        <div className="text-gray-800 leading-relaxed text-base">
          <ReactMarkdown 
            remarkPlugins={[remarkGfm]}
            components={{
              h1: ({children}) => (
                <h1 className="text-3xl font-bold text-gray-900 mb-4 mt-8 first:mt-0">
                  {children}
                </h1>
              ),
              h2: ({children}) => (
                <h2 className="text-2xl font-bold text-gray-900 mb-3 mt-6 first:mt-0">
                  {children}
                </h2>
              ),
              h3: ({children}) => (
                <h3 className="text-xl font-bold text-gray-900 mb-3 mt-6 first:mt-0">
                  {children}
                </h3>
              ),
              h4: ({children}) => (
                <h4 className="text-lg font-semibold text-gray-900 mb-2 mt-4">
                  {children}
                </h4>
              ),
              p: ({children}) => (
                <p className="mb-4 last:mb-0 leading-relaxed">
                  {children}
                </p>
              ),
              ul: ({children}) => (
                <ul className="mb-4 list-disc list-inside space-y-1">
                  {children}
                </ul>
              ),
              ol: ({children}) => (
                <ol className="mb-4 list-decimal list-inside space-y-1">
                  {children}
                </ol>
              ),
              li: ({children}) => (
                <li className="leading-relaxed">
                  {children}
                </li>
              ),
              blockquote: ({children}) => (
                <blockquote className="border-l-4 border-blue-500 pl-4 py-2 my-4 bg-blue-50 rounded-r-lg">
                  <p className="text-gray-700 italic">
                    {children}
                  </p>
                </blockquote>
              ),
              code: ({children}) => (
                <code className="bg-gray-100 px-2 py-1 rounded text-sm font-mono">
                  {children}
                </code>
              ),
              pre: ({children}) => (
                <pre className="bg-gray-900 text-gray-100 p-4 rounded-lg overflow-x-auto my-4">
                  {children}
                </pre>
              ),
            }}
          >
            {(() => {
              const parsedContent = content.replace(/\*\*(.*?)\*\*/g, '**$1**');
              return parsedContent;
            })()}
          </ReactMarkdown>
        </div>
      </div>

      {/* Enhancement suggestions hidden from users - available for future development */}
    </div>
  );
}


// Home component (internal)
function HomeContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  
  // State variables
  const [courseData, setCourseData] = useState<CourseData | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isInitializing, setIsInitializing] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showRecoveryNotification, setShowRecoveryNotification] = useState(false);
  // Use the enhanced file upload hook with priority support
  const {
    uploadFiles,
    handleFileSelection,
    handleUserInstructionsChange,
    handleFileRemove,
    selectedFiles,
    userInstructions,
    isLoading: fileUploadLoading,
    error: fileUploadError,
    progress: fileUploadProgress,
    cancel: cancelFileUpload,
    reset: resetFileUpload,
    hasRecoveredProgress
  } = useFileUpload();
  const [savedCourses, setSavedCourses] = useState<SavedCourse[]>([]);
  const [galleryCourses, setGalleryCourses] = useState<SavedCourse[]>([]);
  const [sortBy, setSortBy] = useState<'date' | 'alphabetical'>('date');
  const [editingCourseId, setEditingCourseId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState<string>('');
  const [currentCourseId, setCurrentCourseId] = useState<string | null>(null);
  
  // Navigation state variables
  const [selectedSectionIdx, setSelectedSectionIdx] = useState<number | null>(null);
  const [selectedSubsectionIdx, setSelectedSubsectionIdx] = useState<number | null>(null);
  const [moduleView, setModuleView] = useState<'notes' | 'quiz' | 'flashcards'>('notes');

  // Quiz interaction state
  const [quizAnswers, setQuizAnswers] = useState<{[key: string]: string}>({});
  const [quizSubmitted, setQuizSubmitted] = useState<{[key: string]: boolean}>({});
  const [quizCompleted, setQuizCompleted] = useState<{[key: string]: boolean}>({});
  const [showIncompleteWarning, setShowIncompleteWarning] = useState(false);
  
  // Competency tracking state
  const [courseProgress, setCourseProgress] = useState<any>(null);
  const [subsectionProgress, setSubsectionProgress] = useState<any>(null);

  // Helper function to change module view and update URL
  const changeModuleView = (view: 'notes' | 'quiz' | 'flashcards') => {
    setModuleView(view);
    if (currentCourseId && selectedSectionIdx !== null && selectedSubsectionIdx !== null) {
      updateURL(currentCourseId, selectedSectionIdx, selectedSubsectionIdx, view);
    }
  };

  // URL state management functions
  const updateURL = (courseId?: string, sectionIdx?: number, subsectionIdx?: number, view?: string) => {
    const params = new URLSearchParams();
    if (courseId) params.set('course', courseId);
    if (sectionIdx !== undefined) params.set('section', sectionIdx.toString());
    if (subsectionIdx !== undefined) params.set('subsection', subsectionIdx.toString());
    if (view) params.set('view', view);
    
    const newURL = params.toString() ? `/dashboard?${params.toString()}` : '/dashboard';
    router.replace(newURL);
  };

  const restoreStateFromURL = async () => {
    const courseId = searchParams.get('course');
    const sectionIdx = searchParams.get('section');
    const subsectionIdx = searchParams.get('subsection');
    const view = searchParams.get('view');

    if (courseId) {
      setCurrentCourseId(courseId);
      // Wait for course to load before setting section/subsection
      await loadCourseForStateRestore(courseId, sectionIdx, subsectionIdx, view);
    }
  };

  const loadCourseForStateRestore = async (
    courseId: string, 
    sectionIdx: string | null, 
    subsectionIdx: string | null, 
    view: string | null
  ) => {
    try {
      const data = await apiRequest<{ course_data: CourseData }>(`/api/courses/${courseId}`);
      setCourseData(data.course_data);
      
      // Now set section/subsection state after course data is loaded
      if (sectionIdx !== null) setSelectedSectionIdx(parseInt(sectionIdx));
      if (subsectionIdx !== null) setSelectedSubsectionIdx(parseInt(subsectionIdx));
      if (view) setModuleView(view as 'notes' | 'quiz' | 'flashcards');
      
      // Load progress data
      await loadCourseProgress(courseId);
      if (sectionIdx && subsectionIdx) {
        await loadSubsectionProgress(courseId, parseInt(sectionIdx), parseInt(subsectionIdx));
      }
    } catch (err: any) {
      console.error('Failed to restore course state:', err);
      if (err instanceof ApiError && err.status === 401) {
        console.log('🔒 Authentication failed while restoring course state, clearing URL');
        router.replace('/dashboard');
      } else {
        setError(err.message || 'Failed to load course');
      }
    }
  };

  // Load saved courses on component mount and restore URL state
  // Initialize the app on first load (wait for authentication)
  useEffect(() => {
    const initializeApp = async () => {
      try {
        await Promise.all([loadSavedCourses(), loadGalleryCourses()]);
        await restoreStateFromURL();
      } finally {
        setIsInitializing(false);
      }
    };
    
    initializeApp();
  }, []);

  // Handle progress recovery notification
  useEffect(() => {
    if (hasRecoveredProgress) {
      setShowRecoveryNotification(true);
    }
  }, [hasRecoveredProgress]);

  // Load saved courses from the backend
  const loadSavedCourses = async () => {
    try {

      const data = await apiRequest<{ courses: SavedCourse[] }>('/api/courses');
      console.log('📚 Loaded courses:', data.courses?.length || 0, 'courses');
      setSavedCourses(data.courses || []);
    } catch (err) {
      console.error('Failed to load saved courses:', err);
      // If it's an authentication error, clear the courses
      if (err instanceof ApiError && err.status === 401) {
        console.log('Authentication error (401), clearing courses');
        setSavedCourses([]);
      } else if (err instanceof Error && err.message.includes('401')) {
        console.log('Authentication error, clearing courses');
        setSavedCourses([]);
      }
    }
  };

  // Load the shared tester gallery (anonymized metadata for all courses)
  const loadGalleryCourses = async () => {
    try {
      const data = await apiRequest<{ courses: SavedCourse[] }>('/api/courses/gallery');
      setGalleryCourses(data.courses || []);
    } catch (err) {
      console.error('Failed to load gallery courses:', err);
      setGalleryCourses([]);
    }
  };

  // Enhanced file upload handler is now provided by the hook

  // Handle generate course click using enhanced upload hook
  const handleGenerateClick = async () => {
    // Clear any previous errors
    setError(null);
    setCourseData(null);
    
    const result = await uploadFiles();
    if (result) {
      setCourseData(result.course_data);
      setCurrentCourseId(result.course_id);
      console.log('🔄 Refreshing course list after successful generation');
      await Promise.all([loadSavedCourses(), loadGalleryCourses()]);
    }
  };

  // Load a course
  const loadCourse = async (courseId: string) => {
    setIsLoading(true); // Set loading state to true
    setError(null); // Clear any previous errors
    
    try {
      const data = await apiRequest<{ course_data: CourseData }>(`/api/courses/${courseId}`);
      setCourseData(data.course_data); // Set the course data to the state
      setCurrentCourseId(courseId); // Set the current course id to the state
      setSelectedSectionIdx(null); // Set the selected section index to null
      setSelectedSubsectionIdx(null); // Set the selected subsection index to null
      setModuleView('notes'); // Set the module view to notes
      updateURL(courseId); // Update URL with course ID
      
      // Load course progress
      await loadCourseProgress(courseId);
    } catch (err: any) { // If there is an error, set the error to the state
      setError(err.message);
    } finally {
      setIsLoading(false);
    }
  };

  // Delete a course
  const deleteCourse = async (courseId: string) => {
    if (!confirm('Are you sure you want to delete this course? This action cannot be undone.')) {
      return;
    }

    try {
      await deleteCourseAPI(courseId);

      // If we're currently viewing the deleted course, clear it
      if (currentCourseId === courseId) {
        setCourseData(null);
        setCurrentCourseId(null);
        setSelectedSectionIdx(null);
        setSelectedSubsectionIdx(null);
      }

      // Reload saved courses and gallery
      await Promise.all([loadSavedCourses(), loadGalleryCourses()]);
    } catch (err: any) {
      setError(err.message);
    }
  };

  // Go to the dashboard
  const goToDashboard = () => {
    setCourseData(null); // Set the course data to null
    setCurrentCourseId(null); // Set the current course id to null
    setSelectedSectionIdx(null); // Set the selected section index to null
    setSelectedSubsectionIdx(null); // Set the selected subsection index to null
    setModuleView('notes'); // Set the module view to notes
    updateURL(); // Clear URL parameters
  };

  const goToCourseOverview = () => {
    // Keep course data but clear section/subsection selection to show course dashboard
    setSelectedSectionIdx(null); // Set the selected section index to null
    setSelectedSubsectionIdx(null); // Set the selected subsection index to null
    setModuleView('notes'); // Set the module view to notes
    if (currentCourseId) {
      updateURL(currentCourseId); // Update URL with just course ID
    }
  };

  // Navigation functions
  // Go to a section
  const goToSection = (sectionIdx: number, subsectionIdx: number = 0, courseId?: string) => {
    setSelectedSectionIdx(sectionIdx); // Set the selected section index to the section index
    setSelectedSubsectionIdx(subsectionIdx); // Set the selected subsection index to the subsection index
    setModuleView('notes'); // Set the module view to notes
    
    // Use provided courseId or fall back to currentCourseId
    const targetCourseId = courseId || currentCourseId;
    
    console.log('goToSection called with:', { sectionIdx, subsectionIdx, courseId, currentCourseId, targetCourseId });
    
    // Update URL with current state
    if (targetCourseId) {
      updateURL(targetCourseId, sectionIdx, subsectionIdx, 'notes');
    }
    
    // Load progress for the new subsection (this will restore quiz state if it exists)
    if (targetCourseId) {
      loadSubsectionProgress(targetCourseId, sectionIdx, subsectionIdx);
      loadCourseProgress(targetCourseId);
    } else {
      console.warn('goToSection called without a valid courseId');
    }
  };

  // Go to the next module
  const goToNextModule = () => {
    if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return; // If the course data is null, the selected section index is null, or the selected subsection index is null, return
    
    const currentSection = courseData.sections[selectedSectionIdx];
    let newSectionIdx = selectedSectionIdx;
    let newSubsectionIdx = selectedSubsectionIdx;
    
    if (selectedSubsectionIdx < currentSection.subsections.length - 1) {
      // Next subsection in current section
      newSubsectionIdx = selectedSubsectionIdx + 1;
    } else if (selectedSectionIdx < courseData.sections.length - 1) {
      // First subsection of next section
      newSectionIdx = selectedSectionIdx + 1;
      newSubsectionIdx = 0;
    }
    
    setSelectedSectionIdx(newSectionIdx);
    setSelectedSubsectionIdx(newSubsectionIdx);
    setModuleView('notes');
    updateURL(currentCourseId!, newSectionIdx, newSubsectionIdx, 'notes');
    resetQuiz(); // Reset quiz state when navigating to a new module
    
    // Load progress for the new subsection
    if (currentCourseId) {
      loadSubsectionProgress(currentCourseId, newSectionIdx, newSubsectionIdx);
    }
  };

  // Go to the previous module
  const goToPrevModule = () => {
    if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return; // If the course data is null, the selected section index is null, or the selected subsection index is null, return
    
    let newSectionIdx = selectedSectionIdx;
    let newSubsectionIdx = selectedSubsectionIdx;
    
    if (selectedSubsectionIdx > 0) {
      // Previous subsection in current section
      newSubsectionIdx = selectedSubsectionIdx - 1;
    } else if (selectedSectionIdx > 0) {
      // Last subsection of previous section
      const prevSection = courseData.sections[selectedSectionIdx - 1];
      newSectionIdx = selectedSectionIdx - 1;
      newSubsectionIdx = prevSection.subsections.length - 1;
    }
    
    setSelectedSectionIdx(newSectionIdx);
    setSelectedSubsectionIdx(newSubsectionIdx);
    setModuleView('notes');
    updateURL(currentCourseId!, newSectionIdx, newSubsectionIdx, 'notes');
    resetQuiz(); // Reset quiz state when navigating to a new module
    
    // Load progress for the new subsection
    if (currentCourseId) {
      loadSubsectionProgress(currentCourseId, newSectionIdx, newSubsectionIdx);
    }
  };

  // Check if there's a next/previous module
  const hasNextModule = () => {
    if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return false;
    const currentSection = courseData.sections[selectedSectionIdx];
    return selectedSubsectionIdx < currentSection.subsections.length - 1 || 
           selectedSectionIdx < courseData.sections.length - 1;
  };

  // Check if there's a previous module
  const hasPrevModule = () => {
    if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return false;
    return selectedSubsectionIdx > 0 || selectedSectionIdx > 0;
  };

  // Format date for display
  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    });
  };

  // Course sorting and management functions
  const getSortedCourses = () => {
    return [...savedCourses].sort((a, b) => {
      if (sortBy === 'alphabetical') {
        return a.title.localeCompare(b.title);
      } else {
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      }
    });
  };

  const startEditing = (courseId: string, currentTitle: string) => {
    setEditingCourseId(courseId);
    setEditingTitle(currentTitle);
  };

  const saveTitle = async (courseId: string) => {
    if (!editingTitle.trim()) return;

    try {
      await renameCourseAPI(courseId, editingTitle.trim());
      
      setSavedCourses(prev => 
        prev.map(course => 
          course.id === courseId ? { ...course, title: editingTitle.trim() } : course
        )
      );
      // Reload courses from backend to ensure persistence
      loadSavedCourses();
    } catch (error) {
      console.error('Failed to rename course:', error);
    } finally {
      setEditingCourseId(null);
      setEditingTitle('');
    }
  };

  const cancelEditing = () => {
    setEditingCourseId(null);
    setEditingTitle('');
  };

  // Quiz interaction functions
  const handleQuizAnswer = (questionIndex: number, selectedAnswer: string) => {
    if (selectedSectionIdx === null || selectedSubsectionIdx === null) return;
    const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, questionIndex);
    console.log(`Answer selected for question ${questionIndex}:`, { quizKey, selectedAnswer });
    setQuizAnswers(prev => {
      const newAnswers = {
        ...prev,
        [quizKey]: selectedAnswer
      };
      console.log('Updated quiz answers:', newAnswers);
      return newAnswers;
    });
  };

  // New function to handle submitting the entire quiz
  const handleQuizCompleteSubmit = () => {
    if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return;
    
    const currentQuiz = getCurrentQuiz();
    const unansweredQuestions: number[] = [];
    
    // Check for unanswered questions
    currentQuiz.forEach((_: any, idx: number) => {
      const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, idx);
      if (!quizAnswers[quizKey]) {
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

  // Function to submit quiz with incomplete answers
  const forceSubmitQuiz = () => {
    setShowIncompleteWarning(false);
    
    // Mark all questions as submitted and fill missing answers as empty/wrong
    const currentQuiz = getCurrentQuiz();
    if (selectedSectionIdx === null || selectedSubsectionIdx === null) return;
    
    const newSubmitted: {[key: string]: boolean} = {};
    const newAnswers = { ...quizAnswers };
    
    currentQuiz.forEach((_: any, idx: number) => {
      const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, idx);
      newSubmitted[quizKey] = true;
      // If no answer was provided, set empty string (will be marked wrong)
      if (!newAnswers[quizKey]) {
        newAnswers[quizKey] = '';
      }
    });
    
    setQuizAnswers(newAnswers);
    setQuizSubmitted(newSubmitted);
    
    // Submit results
    setTimeout(() => {
      submitQuizResults();
    }, 100);
  };


  const resetQuiz = () => {
    const subsectionKey = `${selectedSectionIdx}-${selectedSubsectionIdx}`;
    setQuizAnswers({});
    setQuizSubmitted({});
    setQuizCompleted(prev => ({
      ...prev,
      [subsectionKey]: false
    }));
  };

  const getQuizKey = (sectionIdx: number, subsectionIdx: number, questionIndex: number) => {
    return `${sectionIdx}-${subsectionIdx}-${questionIndex}`;
  };

  // Get quiz data for current subsection
  const getCurrentQuiz = () => {
    if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return [];
    
    const section = courseData.sections[selectedSectionIdx];
    const subsection = section.subsections[selectedSubsectionIdx];
    
    // Quiz is at subsection level
    return subsection.quiz || [];
  };

  // Load course progress
  const loadCourseProgress = async (courseId: string) => {
    if (!courseId) {
      console.warn('loadCourseProgress called with null/undefined courseId');
      return;
    }
    
    try {
      console.log(`Loading course progress for course: ${courseId}`);
      const progress = await apiRequest(`/api/courses/${courseId}/progress`);
      setCourseProgress(progress);
      console.log('Loaded course progress:', progress);
    } catch (err) {
      console.error('Failed to load course progress:', err);
      console.error('Error details:', {
        courseId,
        error: err instanceof Error ? err.message : String(err)
      });
    }
  };

  // Load subsection progress
  const loadSubsectionProgress = async (courseId: string, sectionIdx: number, subsectionIdx: number) => {
    if (!courseId) {
      console.warn('loadSubsectionProgress called with null/undefined courseId');
      return;
    }
    
    try {
      console.log(`Loading subsection progress for course: ${courseId}, section: ${sectionIdx}, subsection: ${subsectionIdx}`);
      const progress = await apiRequest(`/api/courses/${courseId}/sections/${sectionIdx}/subsections/${subsectionIdx}/progress`);
      setSubsectionProgress(progress);
      console.log('Loaded subsection progress:', progress);
      
      // Restore quiz state from saved progress
      if ((progress as any).quiz_results && (progress as any).quiz_results.length > 0) {
        const subsectionKey = `${sectionIdx}-${subsectionIdx}`;
        const restoredAnswers: { [key: string]: string } = {};
        const restoredSubmitted: { [key: string]: boolean } = {};

        (progress as any).quiz_results.forEach((result: any) => {
          const quizKey = getQuizKey(sectionIdx, subsectionIdx, result.question_index);
          restoredAnswers[quizKey] = result.selected_answer;
          restoredSubmitted[quizKey] = true;
        });

        setQuizAnswers(restoredAnswers);
        setQuizSubmitted(restoredSubmitted);

        // Mark quiz as completed if there are results
        setQuizCompleted(prev => ({
          ...prev,
          [subsectionKey]: true
        }));

        console.log('Restored quiz state:', { restoredAnswers, restoredSubmitted, completed: true });
      } else {
        // If there are no quiz results, ensure the quiz is not marked as completed
        const subsectionKey = `${sectionIdx}-${subsectionIdx}`;
        setQuizCompleted(prev => ({
          ...prev,
          [subsectionKey]: false
        }));
        setQuizAnswers({});
        setQuizSubmitted({});
      }
    } catch (err) {
      console.error('Failed to load subsection progress:', err);
      console.error('Error details:', {
        courseId,
        sectionIdx,
        subsectionIdx,
        error: err instanceof Error ? err.message : String(err)
      });
    }
  };

  // Submit quiz results
  const submitQuizResults = async () => {
    if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return;
    
    const currentQuiz = getCurrentQuiz();
    const quizResults = [];
    
    console.log('Submitting quiz results...');
    console.log('Current quiz answers:', quizAnswers);
    console.log('Current quiz submitted:', quizSubmitted);
    
    // Prepare quiz results for submission - include ALL questions
    for (let i = 0; i < currentQuiz.length; i++) {
      const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, i);
      const selectedAnswer = quizAnswers[quizKey] || ''; // Use empty string if no answer
      
      console.log(`Question ${i}:`, { quizKey, selectedAnswer });
      
      // For empty answers, mark as incorrect
      const isCorrect = selectedAnswer && selectedAnswer === currentQuiz[i].answer;
      quizResults.push({
        question_index: i,
        selected_answer: selectedAnswer,
        is_correct: isCorrect
      });
      console.log(`Added result for question ${i}:`, { question_index: i, selected_answer: selectedAnswer, is_correct: isCorrect });
    }
    
    console.log('Final quiz results to submit:', quizResults);
    
    try {
      const requestBody = {
        quiz_results: quizResults
      };
      
      console.log('Submitting to backend:', requestBody);
      
      const result = await apiRequest(`/api/courses/${currentCourseId}/sections/${selectedSectionIdx}/subsections/${selectedSubsectionIdx}/quiz`, {
        method: 'POST',
        body: JSON.stringify(requestBody),
      });
      
      console.log('Quiz results submitted successfully:', result);
        
      // Reload progress to get updated scores
      await loadCourseProgress(currentCourseId!);
      await loadSubsectionProgress(currentCourseId!, selectedSectionIdx, selectedSubsectionIdx);
      
      // Mark quiz as completed and preserve all submitted states
      const subsectionKey = `${selectedSectionIdx}-${selectedSubsectionIdx}`;
      setQuizCompleted(prev => ({
        ...prev,
        [subsectionKey]: true
      }));
      
      // Mark all questions as submitted to show results
      const currentQuiz = getCurrentQuiz();
      const allSubmitted: {[key: string]: boolean} = {};
      currentQuiz.forEach((_: any, idx: number) => {
        const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, idx);
        allSubmitted[quizKey] = true;
      });
      setQuizSubmitted(allSubmitted);
      
      console.log('Quiz submission complete, quiz marked as completed');
      console.log('Current quiz answers after submission:', quizAnswers);
      console.log('Current quiz submitted after submission:', allSubmitted);
    } catch (err) {
      console.error('Failed to submit quiz results:', err);
    }
  };

  // Parse and format lesson content
  const parseLessonContent = (content: string) => {
    // Debug: Log the input content
    console.log('parseLessonContent input:', typeof content, content);
    console.log('Content length:', content?.length);
    console.log('Content preview:', content?.substring(0, 200));
    
    // Content should always be a markdown string from the backend
    if (typeof content === 'string') {
      // Ensure the content has proper markdown structure
      if (!content.includes('## ') && !content.includes('# ')) {
        console.log('Content missing markdown headers');
        return content; // Return as-is, let the calling code handle title addition
      }
      
      return content;
    }
    
    // Fallback for unexpected content types - return content as-is
    console.warn('Unexpected content type:', typeof content);
    return String(content); // Convert to string and return as-is
  };

  // Render module page
  const renderModulePage = () => {
    if (!courseData || selectedSectionIdx === null || selectedSubsectionIdx === null) return null;
    
    const section = courseData.sections[selectedSectionIdx];
    const subsection = section.subsections[selectedSubsectionIdx];

    return (
      <div className="flex w-full min-h-screen bg-gray-50">
        {/* Khan Academy-style sidebar */}
        <aside className="w-80 min-w-80 flex-shrink-0 min-h-screen bg-white border-r border-gray-200 shadow-sm sticky top-0 overflow-y-auto">
          <div className="p-6 border-b border-gray-100">
            <button 
              onClick={goToCourseOverview}
              className="flex items-center gap-2 text-blue-600 hover:text-blue-700 text-sm font-medium transition-colors mb-4"
            >
              <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clipRule="evenodd" />
              </svg>
              Back to Dashboard
            </button>
            <h3 className="text-lg font-bold text-gray-900">Course Content</h3>
          </div>
          
          <nav className="p-4">
            <div className="space-y-2">
              {courseData.sections.map((sec, idx) => (
                <div key={idx} className="space-y-1">
                  <button
                    onClick={() => goToSection(idx, 0, currentCourseId || undefined)}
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
                          onClick={() => goToSection(idx, subIdx, currentCourseId || undefined)}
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
                            {subsec.title}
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
        <main className="flex-1 p-8 min-w-0 overflow-hidden">
          <div className="max-w-5xl mx-auto break-words">
            {/* Khan Academy-style header */}
            <div className="mb-8">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 bg-blue-100 rounded-full flex items-center justify-center">
                    <svg className="w-6 h-6 text-blue-600" fill="currentColor" viewBox="0 0 20 20">
                      <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                    </svg>
                  </div>
                  <div>
                    <h1 className="text-2xl font-bold text-gray-900">
                      {section.title}
                    </h1>
                    <p className="text-gray-600 text-sm">
                      Lesson {selectedSectionIdx + 1}.{selectedSubsectionIdx + 1} • {subsection.title}
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => {
                    alert('📄 Export to PDF feature is coming soon!\n\nWe\'re working on making it easy to export your courses as beautiful PDFs. Stay tuned!');
                  }}
                  className="flex items-center gap-2 px-6 py-3 bg-green-600 hover:bg-green-700 text-white font-medium rounded-lg transition-all duration-200 shadow-md hover:shadow-lg flex-shrink-0 min-w-fit"
                >
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M6 2a2 2 0 00-2 2v12a2 2 0 002 2h8a2 2 0 002-2V7.414A2 2 0 0015.414 6L12 2.586A2 2 0 0010.586 2H6zm5 6a1 1 0 10-2 0v3.586l-1.293-1.293a1 1 0 10-1.414 1.414l3 3a1 1 0 001.414 0l3-3a1 1 0 00-1.414-1.414L11 11.586V8z" clipRule="evenodd" />
                  </svg>
                  Export to PDF
                </button>
              </div>
              
              {/* Progress indicator */}
              <div className="w-full bg-gray-200 rounded-full h-2 mb-4">
                <div 
                  className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                  style={{ 
                    width: `${((selectedSectionIdx * 100) + ((selectedSubsectionIdx + 1) / section.subsections.length) * 100) / courseData.sections.length}%` 
                  }}
                ></div>
              </div>
            </div>

            {/* Khan Academy-style navigation tabs */}
            <div className="flex gap-1 mb-8 bg-gray-100 p-1 rounded-lg">
              <button
                onClick={() => changeModuleView('notes')}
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
              <button
                onClick={() => changeModuleView('quiz')}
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
              <button
                onClick={() => changeModuleView('flashcards')}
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
                            Reading time: ~{Math.ceil(subsection.content.split(' ').length / 200)} min
                          </span>
                          <span className="flex items-center gap-1">
                            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                              <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                            </svg>
                            {subsection.content.split(' ').length} words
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
                      content={(() => {
                        const rawContent = subsection.content;
                        const parsedContent = parseLessonContent(rawContent);
                        
                        // Debug: log the content processing steps
                        console.log('Raw content:', rawContent);
                        console.log('Parsed content:', parsedContent);
                        
                        // Fallback: if parsed content is invalid, use raw content as-is
                        if (!parsedContent || parsedContent.length < 10 || parsedContent === '0 5') {
                          console.log('Using fallback: raw content instead of parsed content');
                          return rawContent || subsection.content;
                        }
                        
                        // Additional validation: ensure the content has proper markdown structure
                        if (!parsedContent.includes('## ') && !parsedContent.includes('# ')) {
                          console.log('Content missing markdown headers, adding fallback header');
                          return `## ${subsection.title}\n\n${parsedContent}`;
                        }
                        
                        // Final validation: ensure the title in the content matches the subsection title
                        const titleMatch = parsedContent.match(/^## (.+?)(?:\n|$)/);
                        if (titleMatch) {
                          const extractedTitle = titleMatch[1].trim();
                          if (extractedTitle !== subsection.title) {
                            console.log(`Title mismatch detected: expected "${subsection.title}", got "${extractedTitle}"`);
                            // Replace the title with the correct one
                            const correctedContent = parsedContent.replace(/^## .+?(?:\n|$)/, `## ${subsection.title}\n`);
                            return correctedContent;
                          }
                        }
                        
                        return parsedContent;
                      })()}
                      contentType={subsection.suggested_content_type}
                      enhancements={subsection.enhancement_suggestions}
                    />
                    
                    {/* Khan Academy-style call-to-action */}
                    <div className="mt-8 pt-6 border-t border-gray-100">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
                          <span className="text-sm text-gray-600">Lesson completed</span>
                        </div>
                        <button 
                          onClick={() => changeModuleView('quiz')}
                          className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 transition-colors duration-200 shadow-sm"
                        >
                          <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                            <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clipRule="evenodd" />
                          </svg>
                          Practice with Quiz
                        </button>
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
                        <button
                          onClick={resetQuiz}
                          className="px-4 py-2 bg-white text-gray-700 rounded-lg border border-gray-300 hover:bg-gray-50 transition-colors duration-200 text-sm font-medium"
                        >
                          Reset Quiz
                        </button>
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
                    
                    <div className="space-y-8">
                      {getCurrentQuiz().map((question: any, idx: number) => {
                        const quizKey = getQuizKey(selectedSectionIdx, selectedSubsectionIdx, idx);
                        const selectedAnswer = quizAnswers[quizKey];
                        const subsectionKey = `${selectedSectionIdx}-${selectedSubsectionIdx}`;
                        const isSubmitted = quizCompleted[subsectionKey];
                        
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
                      {(() => {
                        const subsectionKey = `${selectedSectionIdx}-${selectedSubsectionIdx}`;
                        const isQuizCompleted = quizCompleted[subsectionKey];
                        const currentQuiz = getCurrentQuiz();
                        const answeredCount = currentQuiz.filter((_, idx) => !!quizAnswers[getQuizKey(selectedSectionIdx, selectedSubsectionIdx, idx)]).length;
                        
                        if (currentQuiz.length > 0 && !isQuizCompleted) {
                          return (
                            <div className="mt-8 p-6 bg-gray-50 rounded-lg border border-gray-200">
                              <div className="flex items-center justify-between">
                                <div>
                                  <h3 className="text-lg font-semibold text-gray-900 mb-2">Submit Quiz</h3>
                                  <p className="text-sm text-gray-600">
                                    Answered: {answeredCount} of {currentQuiz.length} questions
                                  </p>
                                </div>
                                <button
                                  onClick={handleQuizCompleteSubmit}
                                  className="px-6 py-3 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-colors duration-200 font-medium"
                                >
                                  Submit Quiz
                                </button>
                              </div>
                            </div>
                          );
                        } else if (isQuizCompleted) {
                          return (
                            <div className="mt-8 p-6 bg-green-50 rounded-lg border border-green-200">
                              <div className="flex items-center justify-between">
                                <div>
                                  <h3 className="text-lg font-semibold text-green-900 mb-2">Quiz Completed!</h3>
                                  <p className="text-sm text-green-700">
                                    You can review your answers above or reset the quiz to try again.
                                  </p>
                                </div>
                                <div className="flex items-center gap-2">
                                  <div className="w-8 h-8 bg-green-100 rounded-full flex items-center justify-center">
                                    <svg className="w-5 h-5 text-green-600" fill="currentColor" viewBox="0 0 20 20">
                                      <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                                    </svg>
                                  </div>
                                </div>
                              </div>
                            </div>
                          );
                        }
                        return null;
                      })()}
                    </div>
                  </div>
                </div>
              )}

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
                    {subsection.flashcards && subsection.flashcards.length > 0 ? (
                      <FlashcardViewer flashcards={subsection.flashcards} />
                    ) : (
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
                onClick={goToPrevModule}
                disabled={!hasPrevModule()}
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
                onClick={goToNextModule}
                disabled={!hasNextModule()}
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
  };

  // Render course dashboard (when a course is selected)
  const renderCourseDashboard = () => {
    if (!courseData) return null;

    return (
      <div className="flex w-full min-h-[70vh] bg-gray-50">
        {/* Khan Academy-style sidebar */}
        <aside className="w-80 min-w-80 flex-shrink-0 min-h-screen bg-white border-r border-gray-200 shadow-sm sticky top-0 overflow-y-auto">
          <div className="p-6 border-b border-gray-100">
            <button 
              onClick={goToDashboard}
              className="flex items-center gap-2 text-blue-600 hover:text-blue-700 text-sm font-medium transition-colors"
            >
              <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clipRule="evenodd" />
              </svg>
              Back to All Courses
            </button>
            <h3 className="text-lg font-bold mt-4 text-gray-900">Course Content</h3>
          </div>
          
          <nav className="p-4">
            <div className="space-y-2">
              {courseData.sections.map((section, idx) => (
                <div key={idx} className="space-y-1">
                  <button
                    onClick={() => goToSection(idx, 0, currentCourseId || undefined)}
                    className="w-full text-left px-3 py-2 rounded-lg transition-all duration-200 text-gray-700 hover:bg-gray-50 hover:text-gray-900"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium">{section.title}</span>
                      <span className="text-xs text-gray-500">{section.subsections.length} lessons</span>
                    </div>
                  </button>
                </div>
              ))}
            </div>
          </nav>
        </aside>

        {/* Main Content */}
        <main className="flex-1 p-8 min-w-0 overflow-hidden">
          <div className="max-w-5xl mx-auto break-words">
            {/* Course header */}
            <div className="mb-8">
              <div className="flex items-center gap-4 mb-6">
                <div className="w-16 h-16 bg-gradient-to-br from-blue-500 to-indigo-600 rounded-xl flex items-center justify-center">
                  <svg className="w-8 h-8 text-white" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                  </svg>
                </div>
                <div className="flex-1">
                  <h1 className="text-3xl font-bold text-gray-900 mb-2">{courseData.course_title}</h1>
                  <p className="text-gray-600">
                    {courseData.sections.length} sections • {courseData.sections.reduce((acc, section) => acc + section.subsections.length, 0)} lessons
                  </p>
                </div>
                {courseProgress && (
                  <div className="text-right">
                    <div className="text-2xl font-bold text-blue-600">
                      {courseProgress.competency_score.toFixed(0)}%
                    </div>
                    <div className="text-sm text-gray-600">Course Competency</div>
                    <div className="w-24 bg-gray-200 rounded-full h-2 mt-1">
                      <div 
                        className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                        style={{ width: `${Math.min(courseProgress.competency_score, 100)}%` }}
                      ></div>
                    </div>
                  </div>
                )}
              </div>
              
              {/* Progress bar */}
              <div className="w-full bg-gray-200 rounded-full h-2 mb-4">
                <div className="bg-blue-600 h-2 rounded-full" style={{ width: '0%' }}></div>
              </div>
              <p className="text-sm text-gray-500">Start your learning journey by selecting a lesson</p>
            </div>

            <h2 className="text-2xl font-bold mb-6 text-gray-900">Course Overview</h2>
            <div className="space-y-6">
              {courseData.sections.map((section, sectionIdx) => (
                <div key={sectionIdx} className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
                  <div className="bg-gradient-to-r from-gray-50 to-blue-50 px-6 py-4 border-b border-gray-100">
                    <div className="flex items-center justify-between">
                      <div>
                        <h3 className="text-xl font-bold text-gray-900">{section.title}</h3>
                        {section.summary && <p className="text-gray-600 text-sm mt-1">{section.summary}</p>}
                      </div>
                      {courseProgress && courseProgress.sections[sectionIdx.toString()] && (
                        <div className="text-right">
                          <div className="text-lg font-bold text-blue-600">
                            {courseProgress.sections[sectionIdx.toString()].competency_score.toFixed(0)}%
                          </div>
                          <div className="text-xs text-gray-600">Section Competency</div>
                        </div>
                      )}
                    </div>
                  </div>
                  <div className="p-6">
                    <div className="grid gap-3 md:grid-cols-2">
                      {section.subsections.map((subsection, subIdx) => (
                        <button
                          key={subIdx}
                          onClick={() => goToSection(sectionIdx, subIdx, currentCourseId || undefined)}
                          className="text-left p-4 bg-gray-50 rounded-lg border border-gray-200 hover:bg-blue-50 hover:border-blue-300 transition-all duration-200 group"
                        >
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-3">
                              <div className="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center group-hover:bg-blue-200 transition-colors">
                                <span className="text-sm font-bold text-blue-600">{sectionIdx + 1}.{subIdx + 1}</span>
                              </div>
                              <div>
                                <div className="text-blue-800 font-medium text-left">{subsection.title}</div>
                                <div className="text-sm text-gray-500 mt-1">Lesson</div>
                              </div>
                            </div>
                            {courseProgress && 
                             courseProgress.sections[sectionIdx.toString()] && 
                             courseProgress.sections[sectionIdx.toString()].subsections[subIdx.toString()] && (
                              <div className="text-right">
                                <div className="text-sm font-bold text-blue-600">
                                  {courseProgress.sections[sectionIdx.toString()].subsections[subIdx.toString()].competency_score.toFixed(0)}%
                                </div>
                                <div className="w-12 bg-gray-200 rounded-full h-1 mt-1">
                                  <div 
                                    className="bg-blue-600 h-1 rounded-full"
                                    style={{ 
                                      width: `${Math.min(courseProgress.sections[sectionIdx.toString()].subsections[subIdx.toString()].competency_score, 100)}%` 
                                    }}
                                  ></div>
                                </div>
                              </div>
                            )}
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </main>
      </div>
    );
  };

  // Render main dashboard (showing saved courses)
  const renderMainDashboard = () => {
    return (
      <div className="w-full max-w-6xl mx-auto">
        {/* Khan Academy-style header */}
        <div className="text-center mb-12">
          <div className="w-20 h-20 bg-gradient-to-br from-blue-500 to-indigo-600 rounded-2xl flex items-center justify-center mx-auto mb-6">
            <svg className="w-10 h-10 text-white" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
            </svg>
          </div>
          <h1 className="text-4xl font-bold mb-4 text-gray-900">Luminate</h1>
          <p className="text-xl text-gray-600 mb-2">
            Your AI-powered course generator
          </p>
          <p className="text-gray-500">
            Transform any PDF into an interactive learning experience
          </p>
        </div>

        {/* Upload Section — hidden when tester quota reached */}
        {savedCourses.length === 0 ? (
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden mb-8">
            <div className="bg-gradient-to-r from-blue-50 to-indigo-50 px-8 py-6 border-b border-gray-100">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-2xl font-bold text-gray-900 mb-2">Generate Your Course</h2>
                  <p className="text-gray-600">
                    Upload a PDF to create your tester course. Each account can generate one course.
                  </p>
                </div>
                <div className="w-12 h-12 bg-blue-100 rounded-full flex items-center justify-center">
                  <svg className="w-6 h-6 text-blue-600" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M3 17a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm3.293-7.707a1 1 0 011.414 0L9 10.586V3a1 1 0 112 0v7.586l1.293-1.293a1 1 0 111.414 1.414l-3 3a1 1 0 01-1.414 0l-3-3a1 1 0 010-1.414z" clipRule="evenodd" />
                  </svg>
                </div>
              </div>
            </div>

            <div className="p-8">
              <FileUpload
                selectedFiles={selectedFiles}
                userInstructions={userInstructions}
                onFileUpload={handleFileSelection}
                onUserInstructionsChange={handleUserInstructionsChange}
                onGenerateClick={handleGenerateClick}
                onFileRemove={handleFileRemove}
                isLoading={fileUploadLoading}
              />
            </div>
          </div>
        ) : (
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-8">
            <p className="text-gray-700">
              You've used your tester quota (1 course per account). Delete your course below to generate a new one, or explore courses created by other testers.
            </p>
          </div>
        )}

        {/* Saved Courses Section */}
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
          <div className="bg-gradient-to-r from-gray-50 to-blue-50 px-8 py-6 border-b border-gray-100">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-2xl font-bold text-gray-900 mb-2">Your Courses</h2>
                <p className="text-gray-600">
                  Continue learning from where you left off
                </p>
              </div>
              <div className="flex items-center gap-4">
                {savedCourses.length > 0 && (
                  <div className="flex items-center gap-2">
                    <span className="text-sm text-gray-600">Sort by:</span>
                    <select
                      value={sortBy}
                      onChange={(e) => setSortBy(e.target.value as 'date' | 'alphabetical')}
                      className="text-sm border border-gray-300 rounded-md px-2 py-1 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <option value="date">Date Created</option>
                      <option value="alphabetical">Alphabetical</option>
                    </select>
                  </div>
                )}
                <div className="w-12 h-12 bg-gray-100 rounded-full flex items-center justify-center">
                  <svg className="w-6 h-6 text-gray-600" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                  </svg>
                </div>
              </div>
            </div>
          </div>
          
          <div className="p-8">
            {savedCourses.length === 0 ? (
              <div className="text-center py-12">
                <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                  <svg className="w-8 h-8 text-gray-400" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                  </svg>
                </div>
                <p className="text-gray-500 text-lg mb-2">No courses yet</p>
                <p className="text-gray-400">Generate your first course by uploading PDF files above.</p>
              </div>
            ) : (
              <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
                {getSortedCourses().map((course) => (
                  <div key={course.id} className="bg-gray-50 rounded-xl p-6 border border-gray-200 hover:shadow-md transition-all duration-200 group flex flex-col h-full">
                    <div className="flex justify-between items-start mb-4">
                      <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center group-hover:bg-blue-200 transition-colors">
                        <svg className="w-5 h-5 text-blue-600" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                        </svg>
                      </div>
                      <button
                        onClick={() => deleteCourse(course.id)}
                        className="text-gray-400 hover:text-red-500 text-sm p-1 transition-colors"
                        title="Delete course"
                      >
                        <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M9 2a1 1 0 00-.894.553L7.382 4H4a1 1 0 000 2v10a2 2 0 002 2h8a2 2 0 002-2V6a1 1 0 100-2h-3.382l-.724-1.447A1 1 0 0011 2H9zM7 8a1 1 0 012 0v6a1 1 0 11-2 0V8zm5-1a1 1 0 00-1 1v6a1 1 0 102 0V8a1 1 0 00-1-1z" clipRule="evenodd" />
                        </svg>
                      </button>
                    </div>
                    
                    <div className="min-h-[4rem] mb-3 flex items-start">
                      {editingCourseId === course.id ? (
                        <input
                          type="text"
                          value={editingTitle}
                          onChange={(e) => setEditingTitle(e.target.value)}
                          onBlur={() => saveTitle(course.id)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') saveTitle(course.id);
                            if (e.key === 'Escape') cancelEditing();
                          }}
                          className="w-full text-lg font-bold text-gray-900 bg-white border border-blue-300 rounded px-2 py-1 focus:outline-none focus:ring-2 focus:ring-blue-500"
                          autoFocus
                        />
                      ) : (
                        <h3 
                          className="text-lg font-bold text-gray-900 line-clamp-2"
                          onDoubleClick={() => startEditing(course.id, course.title)}
                          title="Double-click to edit title"
                        >
                          {course.title}
                        </h3>
                      )}
                    </div>
                    
                    <div className="text-sm text-gray-600 mb-4 space-y-1">
                      <p className="flex items-center gap-2">
                        <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-12a1 1 0 10-2 0v4a1 1 0 00.293.707l2.828 2.829a1 1 0 101.415-1.415L11 9.586V6z" clipRule="evenodd" />
                        </svg>
                        {formatDate(course.created_at)}
                      </p>
                      <p className="flex items-center gap-2">
                        <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M3 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 4a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z" clipRule="evenodd" />
                        </svg>
                        {course.sections_count} sections • {course.subsections_count} lessons
                      </p>
                    </div>
                    
                    <button
                      onClick={() => loadCourse(course.id)}
                      className="w-full bg-blue-600 hover:bg-blue-700 text-white font-medium py-3 px-4 rounded-lg transition-all duration-200 shadow-sm mt-auto"
                    >
                      Continue Learning
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Community Courses — anonymized gallery of courses made by other testers */}
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden mt-8">
          <div className="bg-gradient-to-r from-indigo-50 to-purple-50 px-8 py-6 border-b border-gray-100">
            <div>
              <h2 className="text-2xl font-bold text-gray-900 mb-2">Community Courses</h2>
              <p className="text-gray-600">
                Browse anonymized courses generated by other testers.
              </p>
            </div>
          </div>

          <div className="p-8">
            {galleryCourses.filter(c => !savedCourses.some(sc => sc.id === c.id)).length === 0 ? (
              <p className="text-gray-500 text-center py-6">No other tester courses yet — you're early.</p>
            ) : (
              <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
                {galleryCourses
                  .filter(c => !savedCourses.some(sc => sc.id === c.id))
                  .map((course) => (
                    <div key={course.id} className="bg-gray-50 rounded-xl p-6 border border-gray-200 hover:shadow-md transition-all duration-200 group flex flex-col h-full">
                      <div className="w-10 h-10 bg-indigo-100 rounded-lg flex items-center justify-center mb-4">
                        <svg className="w-5 h-5 text-indigo-600" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM7 9a1 1 0 011-1h4a1 1 0 110 2H8a1 1 0 01-1-1zm0 3a1 1 0 011-1h4a1 1 0 110 2H8a1 1 0 01-1-1z" clipRule="evenodd" />
                        </svg>
                      </div>
                      <h3 className="text-lg font-bold text-gray-900 mb-3 line-clamp-2 min-h-[3.5rem]">{course.title}</h3>
                      <div className="text-sm text-gray-600 mb-4 space-y-1">
                        <p>{formatDate(course.created_at)}</p>
                        <p>{course.sections_count} sections • {course.subsections_count} lessons</p>
                      </div>
                      <button
                        onClick={() => loadCourse(course.id)}
                        className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-medium py-3 px-4 rounded-lg transition-all duration-200 shadow-sm mt-auto"
                      >
                        View Course
                      </button>
                    </div>
                  ))}
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  // Show loading screen while initializing
  if (isInitializing) {
    return (
      <ProtectedRoute>
        <AuthHeader />
        <main className="flex min-h-screen flex-col items-center justify-center">
          <div className="text-center">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto mb-4"></div>
            <p className="text-gray-600">Loading your workspace...</p>
          </div>
        </main>
      </ProtectedRoute>
    );
  }

  return (
    <ProtectedRoute>
      <AuthHeader />
      <ProgressRecoveryNotification 
        isVisible={showRecoveryNotification}
        onDismiss={() => setShowRecoveryNotification(false)}
      />
      <main className="flex min-h-screen flex-col items-center p-12 md:p-24">
      {error && <div className="text-red-500 bg-red-100 p-4 rounded-lg mb-8 w-full max-w-6xl">{error}</div>}

      {/* Progress Bar UI */}
      {fileUploadLoading && fileUploadProgress && (
        <div className="w-full max-w-4xl mx-auto mb-8">
          <div className="bg-white border border-blue-200 rounded-xl p-6 shadow-lg">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 bg-blue-100 rounded-full flex items-center justify-center">
                  {fileUploadProgress.error ? (
                    <svg className="w-5 h-5 text-red-500" fill="currentColor" viewBox="0 0 20 20">
                      <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                    </svg>
                  ) : fileUploadProgress.percent >= 100 ? (
                    <svg className="w-5 h-5 text-green-500" fill="currentColor" viewBox="0 0 20 20">
                      <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                    </svg>
                  ) : (
                    <svg className="w-5 h-5 text-blue-500 animate-spin" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                    </svg>
                  )}
                </div>
                <div>
                  <h3 className="text-lg font-semibold text-gray-900">
                    {fileUploadProgress.error ? 'Error' : fileUploadProgress.percent >= 100 ? 'Complete!' : 'Generating Course...'}
                  </h3>
                  <p className="text-sm text-gray-600">{fileUploadProgress.phase}</p>
                </div>
              </div>
              <div className="flex items-center gap-4">
                <div className="text-right">
                  <div className="text-2xl font-bold text-blue-600">{fileUploadProgress.percent}%</div>
                  <div className="text-xs text-gray-500">Progress</div>
                </div>
                {fileUploadProgress.percent < 100 && !fileUploadProgress.error && (
                  <button
                    onClick={() => {
                      if (confirm('Are you sure you want to cancel course generation?')) {
                        cancelFileUpload();
                      }
                    }}
                    className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-red-500"
                  >
                    Cancel
                  </button>
                )}
              </div>
            </div>
            
            <div className="w-full bg-gray-200 rounded-full h-2 mb-4">
              <div
                className={`h-2 rounded-full transition-all duration-500 ${
                  fileUploadProgress.error ? 'bg-red-500' : fileUploadProgress.percent >= 100 ? 'bg-green-500' : 'bg-blue-500'
                }`}
                style={{ width: `${Math.min(fileUploadProgress.percent, 100)}%` }}
              ></div>
            </div>
            
            {fileUploadProgress.error && (
              <div className="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg">
                <div className="flex items-center gap-2">
                  <svg className="w-4 h-4 text-red-500" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                  </svg>
                  <span className="text-sm text-red-700 font-medium">Error: {fileUploadProgress.error}</span>
                </div>
              </div>
            )}
            
            {fileUploadProgress.percent >= 100 && !fileUploadProgress.error && (
              <div className="mt-4 p-3 bg-green-50 border border-green-200 rounded-lg">
                <div className="flex items-center gap-2">
                  <svg className="w-4 h-4 text-green-500" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                  </svg>
                  <span className="text-sm text-green-700 font-medium">Course generation completed successfully!</span>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Main Dashboard (no course selected) */}
      {!courseData && renderMainDashboard()}

      {/* Course Content (when a course is selected) */}
      {courseData && (
        <div className="w-full">
          {selectedSectionIdx !== null && selectedSubsectionIdx !== null
            ? renderModulePage()
            : renderCourseDashboard()}
        </div>
      )}
    </main>
    </ProtectedRoute>
  );
}

export default function Home() {
  return (
    <Suspense fallback={<div>Loading...</div>}>
      <HomeContent />
    </Suspense>
  );
}