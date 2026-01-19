import { useState, useEffect } from 'react';
import { initializeCourseGeneration, generateCourse, cancelCourseGeneration } from '@/services/courseService';
import { useProgressTracking, useProgressRecovery } from './useProgress';
import { analytics } from '@/utils/analytics';

export function useFileUpload() {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [progressId, setProgressId] = useState<string | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [userInstructions, setUserInstructions] = useState<string>('');
  
  const { progress, isConnected } = useProgressTracking(progressId);
  const { recoveredProgressId, clearRecoveredProgress } = useProgressRecovery();

  // Handle progress recovery on mount
  useEffect(() => {
    console.log('🔍 Progress recovery check:', { recoveredProgressId, progressId, hasRecovered: Boolean(recoveredProgressId && !progressId) });
    if (recoveredProgressId && !progressId) {
      console.log('🔄 Reconnecting to recovered progress:', recoveredProgressId);
      setProgressId(recoveredProgressId);
      setIsLoading(true); // Show loading state while reconnecting
    }
  }, [recoveredProgressId, progressId]);

  const handleFileSelection = (files: File[]) => {
    if (!files) return;

    const newFiles: File[] = Array.from(files);
    setSelectedFiles(prev => {
      const updatedFiles = [...prev, ...newFiles];
      
      // Track Files Uploaded event
      const totalSizeMB = updatedFiles.reduce((total, file) => total + file.size, 0) / (1024 * 1024);
      analytics.filesUploaded({
        file_count: updatedFiles.length,
        total_file_size_mb: Math.round(totalSizeMB * 100) / 100 // Round to 2 decimal places
      });
      
      return updatedFiles;
    });
  };

  const handleUserInstructionsChange = (instructions: string) => {
    setUserInstructions(instructions);
  };

  const handleFileRemove = (index: number) => {
    setSelectedFiles(prev => prev.filter((_, i) => i !== index));
  };

  const uploadFiles = async () => {
    if (!selectedFiles || selectedFiles.length === 0) {
      setError('No files selected');
      return null;
    }

    setIsLoading(true);
    setError(null);

    // Track Course Creation Started
    analytics.courseCreationStarted();

    const startTime = Date.now();

    try {
      // Initialize progress tracking
      const { progress_id } = await initializeCourseGeneration();
      console.log('💾 Setting progress ID for storage:', progress_id);
      setProgressId(progress_id);

      // Create a proper FileList-like object
      const filesForUpload = Object.assign(selectedFiles, {
        item: (index: number) => selectedFiles[index] || null,
      }) as unknown as FileList;

      // Generate course with user instructions
      const result = await generateCourse(filesForUpload, progress_id, userInstructions);
      
      // Track Course Generation Succeeded - THE MOST IMPORTANT METRIC
      if (result && result.success) {
        const processingTimeSeconds = (Date.now() - startTime) / 1000;
        const moduleCount = result.course_data?.sections?.reduce(
          (total: number, section: any) => total + (section.subsections?.length || 0), 
          0
        ) || 0;
        
        // Extract file types
        const sourceTypes = selectedFiles.map(file => {
          const extension = file.name.split('.').pop()?.toUpperCase() || 'UNKNOWN';
          return extension === 'PDF' ? 'PDF' : extension;
        });

        analytics.courseGenerationSucceeded({
          processing_time_seconds: Math.round(processingTimeSeconds * 10) / 10, // Round to 1 decimal
          module_count: moduleCount,
          source_types: sourceTypes
        });
      }
      
      return result;
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Failed to upload files';
      setError(errorMessage);
      return null;
    } finally {
      setIsLoading(false);
      // Keep progressId for tracking, will be cleared when progress is complete
    }
  };

  const cancel = async () => {
    if (progressId) {
      try {
        await cancelCourseGeneration(progressId);
        console.log('Course generation cancelled successfully');
      } catch (err) {
        console.error('Failed to cancel course generation:', err);
      }
    }
    reset();
  };

  const reset = () => {
    setError(null);
    setProgressId(null);
    setIsLoading(false);
    setSelectedFiles([]);
    setUserInstructions('');
    // Clear any recovered progress when resetting
    clearRecoveredProgress();
  };

  return {
    uploadFiles,
    handleFileSelection,
    handleUserInstructionsChange,
    handleFileRemove,
    selectedFiles,
    userInstructions,
    isLoading,
    error,
    progress,
    isConnected,
    progressId,
    cancel,
    reset,
    hasRecoveredProgress: Boolean(recoveredProgressId && progressId === recoveredProgressId)
  };
}