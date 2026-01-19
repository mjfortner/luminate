import { createServerClient } from '@supabase/ssr'
import { NextResponse, type NextRequest } from 'next/server'

export async function middleware(request: NextRequest) {
  console.log('🔧 Middleware running for path:', request.nextUrl.pathname)
  
  // Allow test routes and root path
  if (request.nextUrl.pathname.startsWith('/test-') || request.nextUrl.pathname === '/') {
    console.log('🔧 Middleware allowing test route or root path')
    return NextResponse.next()
  }
  
  // For now, allow all other routes too (we can add auth back later)
  console.log('🔧 Middleware allowing all routes for now')
  return NextResponse.next()
}

export const config = {
  matcher: [
    /*
     * Match all request paths except for the ones starting with:
     * - _next/static (static files)
     * - _next/image (image optimization files)
     * - favicon.ico (favicon file)
     * Feel free to modify this pattern to include more paths.
     */
    '/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)',
  ],
}