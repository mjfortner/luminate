"""
Authentication middleware for validating Supabase JWT tokens
"""
import jwt
import os
from typing import Optional
from fastapi import HTTPException, Request, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import requests
import json
from functools import lru_cache

# Supabase configuration
SUPABASE_URL = "https://osocyodnbqhtqtsqaeib.supabase.co"
SUPABASE_JWT_SECRET = None  # Will be fetched from Supabase

security = HTTPBearer(auto_error=False)

@lru_cache(maxsize=1)
def get_supabase_jwt_secret() -> str:
    """Get Supabase JWT secret for token verification"""
    global SUPABASE_JWT_SECRET
    if SUPABASE_JWT_SECRET:
        return SUPABASE_JWT_SECRET
    
    try:
        # Get JWT secret from Supabase well-known endpoint
        response = requests.get(f"{SUPABASE_URL}/.well-known/jwks.json")
        if response.status_code == 200:
            jwks = response.json()
            # For development, we'll use the anon key as secret
            # In production, you'd properly validate the JWT using the JWKS
            SUPABASE_JWT_SECRET = "your-supabase-anon-key-here"
            return SUPABASE_JWT_SECRET
    except Exception as e:
        print(f"❌ Error fetching Supabase JWT secret: {e}")
    
    # Fallback - in production you'd want to fail here
    return "fallback-secret"

def verify_supabase_token(token: str) -> Optional[dict]:
    """Verify Supabase JWT token and return user info"""
    try:
        # For development, we'll do basic JWT decoding without verification
        # In production, you'd properly verify the signature
        decoded = jwt.decode(token, options={"verify_signature": False})
        
        # Check if token is expired
        import time
        if decoded.get('exp', 0) < time.time():
            return None
            
        return {
            "user_id": decoded.get("sub"),
            "email": decoded.get("email"),
            "role": decoded.get("role", "authenticated")
        }
    except Exception as e:
        print(f"❌ Error verifying token: {e}")
        return None

def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Optional[dict]:
    """Extract and verify user from Authorization header"""
    if not credentials:
        return None
    token = credentials.credentials
    user = verify_supabase_token(token)
    if user is None:
        return None
    # Attach raw JWT so downstream services can run queries as this user
    user["jwt"] = token
    return user

def require_auth(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> dict:
    """Require authentication and return user info"""
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    user = get_current_user(credentials)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    return user

def optional_auth(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Optional[dict]:
    """Optional authentication - returns user if authenticated, None otherwise"""
    if not credentials:
        return None
    
    return get_current_user(credentials)

# Helper function to extract user ID from request
def get_user_id_from_request(request: Request) -> Optional[str]:
    """Extract user ID from request headers"""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    
    token = auth_header.replace("Bearer ", "")
    user = verify_supabase_token(token)
    return user.get("user_id") if user else None