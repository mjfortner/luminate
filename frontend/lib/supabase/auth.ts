'use client'

import { createClient } from './client'
import type { User } from '@supabase/supabase-js'

// Shared auth state management following Supabase recommendations
class AuthManager {
  private static instance: AuthManager
  private supabase = createClient()
  private listeners: Set<(user: User | null) => void> = new Set()
  private currentUser: User | null = null
  private initialized = false

  static getInstance(): AuthManager {
    if (!AuthManager.instance) {
      AuthManager.instance = new AuthManager()
    }
    return AuthManager.instance
  }

  async initialize(): Promise<User | null> {
    console.log('🔐 AuthManager initializing...')
    
    if (this.initialized) {
      console.log('🔐 AuthManager already initialized, returning:', !!this.currentUser)
      return this.currentUser
    }

    try {
      console.log('🔐 AuthManager getting user from Supabase...')
      const { data: { user } } = await this.supabase.auth.getUser()
      this.currentUser = user
      this.initialized = true

      console.log('🔐 AuthManager initialized with user:', !!user)

      // Set up auth state listener
      this.supabase.auth.onAuthStateChange((event, session) => {
        const newUser = session?.user ?? null
        console.log('🔐 AuthManager auth state changed:', event, !!newUser)
        this.currentUser = newUser
        this.notifyListeners(newUser)
      })

      return user
    } catch (error) {
      console.error('🔐 Auth initialization error:', error)
      this.currentUser = null
      this.initialized = true
      return null
    }
  }

  subscribe(callback: (user: User | null) => void): () => void {
    this.listeners.add(callback)
    return () => {
      this.listeners.delete(callback)
    }
  }

  private notifyListeners(user: User | null) {
    this.listeners.forEach(callback => callback(user))
  }

  getCurrentUser(): User | null {
    return this.currentUser
  }

  async signIn(email: string, password: string) {
    const { error } = await this.supabase.auth.signInWithPassword({
      email,
      password,
    })
    if (error) throw error
  }

  async signUp(email: string, password: string) {
    const { data, error } = await this.supabase.auth.signUp({
      email,
      password,
    })
    if (error) throw error
    return data
  }

  async signOut() {
    const { error } = await this.supabase.auth.signOut()
    if (error) throw error
  }
}

export const authManager = AuthManager.getInstance()