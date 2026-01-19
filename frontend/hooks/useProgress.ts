import { useState, useEffect, useRef } from 'react';
import { ProgressUpdate } from '@/types/progress';
import { createProgressEventSource } from '@/services/progressService';

const PROGRESS_STORAGE_KEY = 'luminate_active_progress_id';

export function useProgressTracking(progressId: string | null) {
  const [progress, setProgress] = useState<ProgressUpdate | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const eventSourceRef = useRef<EventSource | null>(null);

  // Persist progress ID to localStorage for recovery after page reload
  useEffect(() => {
    if (progressId) {
      console.log('💾 Storing progress ID in localStorage:', progressId);
      localStorage.setItem(PROGRESS_STORAGE_KEY, progressId);
      // Verify it was stored
      const stored = localStorage.getItem(PROGRESS_STORAGE_KEY);
      console.log('✅ Verified localStorage storage:', stored);
    }
  }, [progressId]);

  useEffect(() => {
    if (!progressId) {
      setProgress(null);
      setIsConnected(false);
      // Don't clear localStorage here - let the recovery logic handle it
      // Only clear localStorage when explicitly completed or errored
      return;
    }

    console.log('🔌 Starting progress tracking for ID:', progressId);

    // Initialize progress when starting tracking
    setProgress({
      percent: 0,
      phase: 'Connecting to progress stream...',
    });

    try {
      // Create EventSource for server-sent events
      const eventSource = createProgressEventSource(progressId);
      eventSourceRef.current = eventSource;

      eventSource.onopen = () => {
        console.log('✅ Progress tracking connected to:', progressId);
        setIsConnected(true);
      };

      eventSource.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          console.log('📊 Progress update received:', data);
          setProgress(data);
          
          // Handle specific error cases
          if (data.error) {
            if (data.error.includes('Progress not found') || data.error.includes('Progress expired')) {
              console.log('🔄 Progress expired, but task may still be running. Connection will retry.');
              // Don't close connection immediately - let it retry in case task recreates progress
            } else {
              // Other errors should close the connection
              eventSource.close();
              setIsConnected(false);
              localStorage.removeItem(PROGRESS_STORAGE_KEY);
            }
          }
          
          // Close connection when complete
          if (data.percent >= 100) {
            eventSource.close();
            setIsConnected(false);
            localStorage.removeItem(PROGRESS_STORAGE_KEY);
          }
        } catch (error) {
          console.error('Failed to parse progress data:', error);
        }
      };

      eventSource.onerror = (error) => {
        console.error('❌ Progress tracking error for ID:', progressId, error);
        console.error('EventSource readyState:', eventSource.readyState);
        setIsConnected(false);
        eventSource.close();
        // Set progress to null to prevent showing progress UI when there's an error
        setProgress(null);
      };

      // Cleanup function
      return () => {
        if (eventSourceRef.current) {
          eventSourceRef.current.close();
          setIsConnected(false);
        }
      };
    } catch (error) {
      console.error('Failed to initialize progress tracking:', error);
      setProgress(null);
      setIsConnected(false);
    }
  }, [progressId]);

  const disconnect = () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      setIsConnected(false);
    }
    setProgress(null);
  };

  return {
    progress,
    isConnected,
    disconnect,
  };
}

// Hook to recover active progress after page reload
export function useProgressRecovery() {
  const [recoveredProgressId, setRecoveredProgressId] = useState<string | null>(null);
  
  useEffect(() => {
    // Check for stored progress ID on mount
    const storedProgressId = localStorage.getItem(PROGRESS_STORAGE_KEY);
    console.log('📦 Checking localStorage for progress ID:', storedProgressId);
    if (storedProgressId) {
      console.log('📦 Recovered active progress ID from localStorage:', storedProgressId);
      setRecoveredProgressId(storedProgressId);
    } else {
      console.log('📦 No stored progress ID found');
    }
  }, []);
  
  const clearRecoveredProgress = () => {
    localStorage.removeItem(PROGRESS_STORAGE_KEY);
    setRecoveredProgressId(null);
  };
  
  return {
    recoveredProgressId,
    clearRecoveredProgress,
  };
}