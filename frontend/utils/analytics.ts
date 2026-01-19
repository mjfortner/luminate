import posthog from 'posthog-js'

// Type definitions for event properties
interface UserSignedUpProps {
  school: string
  major: string
}

interface FilesUploadedProps {
  file_count: number
  total_file_size_mb: number
}

interface CourseGenerationSucceededProps {
  processing_time_seconds: number
  module_count: number
  source_types: string[]
}

interface ModuleContentViewedProps {
  content_type: 'Summary' | 'Quiz' | 'Flashcards'
}

interface QuizCompletedProps {
  score_percentage: number
  questions_answered: number
}

interface ChatbotInteractionStartedProps {
  trigger_method: 'Right-Click' | 'Main Tab'
}

// Analytics utility class
class Analytics {
  private isPostHogAvailable(): boolean {
    return typeof posthog !== 'undefined' && posthog.__loaded;
  }

  // User identification
  identify(userId: string, properties: UserSignedUpProps) {
    try {
      if (!this.isPostHogAvailable()) {
        console.log('📊 Analytics: PostHog not available, skipping identification');
        return;
      }
      posthog.identify(userId, {
        email: properties.school ? `${userId}@${properties.school.toLowerCase().replace(/\s+/g, '')}.edu` : undefined,
        school: properties.school,
        major: properties.major
      })
    } catch (error) {
      console.warn('Analytics identify failed:', error);
    }
  }

  // 1. ACTIVATION FUNNEL EVENTS
  
  // Track when user signs up
  userSignedUp(properties: UserSignedUpProps) {
    try {
      if (!this.isPostHogAvailable()) {
        console.log('📊 Analytics: PostHog not available, skipping user signed up event');
        return;
      }
      console.log('📊 PostHog Event: User Signed Up', properties)
      posthog.capture('User Signed Up', properties)
    } catch (error) {
      console.warn('Analytics userSignedUp failed:', error);
    }
  }

  // Track when user starts creating a course
  courseCreationStarted() {
    try {
      if (!this.isPostHogAvailable()) {
        console.log('📊 Analytics: PostHog not available, skipping course creation started event');
        return;
      }
      posthog.capture('Course Creation Started')
    } catch (error) {
      console.warn('Analytics courseCreationStarted failed:', error);
    }
  }

  // Track when files are uploaded
  filesUploaded(properties: FilesUploadedProps) {
    try {
      if (!this.isPostHogAvailable()) {
        console.log('📊 Analytics: PostHog not available, skipping files uploaded event');
        return;
      }
      posthog.capture('Files Uploaded', properties)
    } catch (error) {
      console.warn('Analytics filesUploaded failed:', error);
    }
  }

  // Track successful course generation - THE MOST IMPORTANT METRIC
  courseGenerationSucceeded(properties: CourseGenerationSucceededProps) {
    try {
      if (!this.isPostHogAvailable()) {
        console.log('📊 Analytics: PostHog not available, skipping course generation succeeded event');
        return;
      }
      console.log('🎯 PostHog Event: Course Generation Succeeded', properties)
      posthog.capture('Course Generation Succeeded', properties)
    } catch (error) {
      console.warn('Analytics courseGenerationSucceeded failed:', error);
    }
  }

  // 2. ENGAGEMENT LOOP EVENTS

  // Track when user views module content
  moduleContentViewed(properties: ModuleContentViewedProps) {
    posthog.capture('Module Content Viewed', properties)
  }

  // Track when user completes a quiz
  quizCompleted(properties: QuizCompletedProps) {
    posthog.capture('Quiz Completed', properties)
  }

  // Track when user starts chatbot interaction
  chatbotInteractionStarted(properties: ChatbotInteractionStartedProps) {
    posthog.capture('Chatbot Interaction Started', properties)
  }

  // 3. VIRAL & SOCIAL LOOP EVENTS (for future public MVP launch)
  
  // Track when a Byndr is made public
  byndrMadePublic(properties: { class_name: string; creator_user_id: string }) {
    posthog.capture('Byndr Made Public', properties)
  }

  // Track when a Byndr is shared
  byndrShared(properties: { share_method: string; sharer_user_id: string }) {
    posthog.capture('Byndr Shared', properties)
  }

  // Track when new user comes from share link
  newUserFromShareLink(properties: { original_sharer_user_id: string; byndr_id: string }) {
    posthog.capture('New User from Share Link', properties)
  }
}

// Export singleton instance
export const analytics = new Analytics()

// Export types for use in components
export type {
  UserSignedUpProps,
  FilesUploadedProps,
  CourseGenerationSucceededProps,
  ModuleContentViewedProps,
  QuizCompletedProps,
  ChatbotInteractionStartedProps
}