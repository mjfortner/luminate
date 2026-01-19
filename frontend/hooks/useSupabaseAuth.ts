'use client'

import { useState, useEffect } from 'react'
import { authManager } from '@/lib/supabase/auth'
import type { User } from '@supabase/supabase-js'

export function useSupabaseAuth() {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let mounted = true

    const initializeAuth = async () => {
      const currentUser = await authManager.initialize()
      if (mounted) {
        setUser(currentUser)
        setLoading(false)
      }
    }

    const unsubscribe = authManager.subscribe((newUser) => {
      if (mounted) {
        setUser(newUser)
        setLoading(false)
      }
    })

    initializeAuth()

    return () => {
      mounted = false
      unsubscribe()
    }
  }, [])

  return {
    user,
    loading,
    signIn: authManager.signIn.bind(authManager),
    signUp: authManager.signUp.bind(authManager),
    signOut: authManager.signOut.bind(authManager),
  }
}