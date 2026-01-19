'use client';

import { useState, useCallback } from 'react';
import * as api from '@/utils/api-utils';

export function useProgressManagement() {
  const [courseProgress, setCourseProgress] = useState<any>(null);
  const [subsectionProgress, setSubsectionProgress] = useState<any>(null);

  const loadCourseProgress = useCallback(async (courseId: string) => {
    try {
      const progress = await api.loadCourseProgress(courseId);
      if (progress) {
        setCourseProgress(progress);
      }
    } catch (err) {
      console.error('Failed to load course progress:', err);
    }
  }, []);

  const loadSubsectionProgress = useCallback(async (
    courseId: string, 
    sectionIdx: number, 
    subsectionIdx: number,
    onProgressLoaded?: (progress: any) => void
  ) => {
    try {
      const progress = await api.loadSubsectionProgress(courseId, sectionIdx, subsectionIdx);
      if (progress) {
        setSubsectionProgress(progress);
        if (onProgressLoaded) {
          onProgressLoaded(progress);
        }
      }
    } catch (err) {
      console.error('Failed to load subsection progress:', err);
    }
  }, []);

  return {
    courseProgress,
    subsectionProgress,
    setCourseProgress,
    setSubsectionProgress,
    loadCourseProgress,
    loadSubsectionProgress
  };
}