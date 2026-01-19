// app/providers.tsx
'use client'
import posthog from 'posthog-js'
import { PostHogProvider } from 'posthog-js/react'
import { ReactNode } from 'react'

if (typeof window !== 'undefined') {
  try {
    posthog.init('phc_9uYamPYOaMt6Uaw0ZQ4EAbzez0ExrfaaIStOXBW1VDF', {
      api_host: 'https://us.i.posthog.com',
      person_profiles: 'identified_only', // Only create profiles for identified users
      capture_pageview: true, // Automatically capture page views
      capture_pageleave: true, // Capture when users leave pages
      loaded: function(posthog) {
        // PostHog loaded successfully
        console.log('📊 PostHog initialized successfully');
      },
      // Handle blocked requests gracefully
      autocapture: false, // Disable autocapture to reduce blocked requests
      disable_session_recording: true, // Disable session recording
    })
  } catch (error) {
    console.warn('PostHog initialization failed (likely blocked by ad blocker):', error);
  }
}

interface PHProviderProps {
  children: ReactNode
}

export function PHProvider({ children }: PHProviderProps) {
  // Always render children immediately, don't wait for PostHog
  if (typeof window === 'undefined') {
    return <>{children}</>
  }
  
  // If PostHog failed to load, render without analytics
  try {
    if (!posthog || !posthog.__loaded) {
      console.warn('PostHog not loaded, rendering without analytics')
      return <>{children}</>
    }
    return <PostHogProvider client={posthog}>{children}</PostHogProvider>
  } catch (error) {
    console.warn('PostHog provider error, rendering without analytics:', error)
    return <>{children}</>
  }
}