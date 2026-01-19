"""
Debug routes for testing course storage and authentication
"""
import json
import os
import time
from typing import Optional
from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from middleware.auth_middleware import require_auth, optional_auth, security, get_current_user
from services.progress_service import get_user_courses, load_courses, load_user_progress
from config.settings import COURSES_FILE, USER_PROGRESS_FILE

router = APIRouter()

@router.get("/api/debug/auth-test")
async def test_auth(user: dict = Depends(require_auth)):
    """Test authentication and return user info"""
    return {
        "status": "authenticated",
        "user": user,
        "message": "Authentication working correctly"
    }

@router.get("/api/debug/auth-optional")
async def test_auth_optional(user: Optional[dict] = Depends(optional_auth)):
    """Test optional authentication"""
    if user:
        return {
            "status": "authenticated",
            "user": user,
            "message": "Authentication working correctly"
        }
    else:
        return {
            "status": "not_authenticated",
            "user": None,
            "message": "No authentication provided"
        }

@router.get("/api/debug/raw-token")
async def test_raw_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """Test raw token extraction"""
    if not credentials:
        return {
            "status": "no_credentials",
            "message": "No Authorization header found"
        }
    
    token = credentials.credentials
    user = get_current_user(credentials)
    
    return {
        "status": "token_received",
        "token_length": len(token),
        "token_preview": token[:20] + "..." if len(token) > 20 else token,
        "user": user,
        "message": "Token received and processed"
    }

@router.get("/api/debug/courses/{user_id}")
async def get_user_courses_debug(user_id: str):
    """Debug: Get courses for a specific user (bypass auth for testing)"""
    try:
        user_courses = get_user_courses(user_id)
        courses = user_courses.get("courses", {})
        
        return {
            "status": "success",
            "user_id": user_id,
            "course_count": len(courses),
            "courses": list(courses.values())
        }
    except Exception as e:
        return {
            "status": "error",
            "user_id": user_id,
            "error": str(e)
        }

@router.get("/api/debug/database-status")
async def database_status():
    """Check the status of both database files"""
    try:
        # Check courses.json
        courses_exists = os.path.exists(COURSES_FILE)
        courses_size = os.path.getsize(COURSES_FILE) if courses_exists else 0
        
        courses_data = {}
        if courses_exists:
            with open(COURSES_FILE, 'r') as f:
                courses_data = json.load(f)
        
        # Check user_progress.json
        progress_exists = os.path.exists(USER_PROGRESS_FILE)
        progress_size = os.path.getsize(USER_PROGRESS_FILE) if progress_exists else 0
        
        progress_data = {}
        if progress_exists:
            with open(USER_PROGRESS_FILE, 'r') as f:
                progress_data = json.load(f)
        
        # Analyze data
        total_courses = len(courses_data.get("courses", {}))
        total_users = len(progress_data.get("users", {}))
        
        # User course counts
        user_course_counts = {}
        for course_id, course_data in courses_data.get("courses", {}).items():
            user_id = course_data.get("user_id", "unknown")
            user_course_counts[user_id] = user_course_counts.get(user_id, 0) + 1
        
        # Progress course counts
        progress_course_counts = {}
        for user_id, user_data in progress_data.get("users", {}).items():
            course_count = len(user_data.get("courses", {}))
            if course_count > 0:
                progress_course_counts[user_id] = course_count
        
        return {
            "status": "success",
            "files": {
                "courses.json": {
                    "exists": courses_exists,
                    "size_bytes": courses_size,
                    "total_courses": total_courses,
                    "user_course_counts": user_course_counts
                },
                "user_progress.json": {
                    "exists": progress_exists,
                    "size_bytes": progress_size,
                    "total_users": total_users,
                    "progress_course_counts": progress_course_counts
                }
            },
            "analysis": {
                "courses_with_progress_but_no_content": [],
                "users_with_courses": list(user_course_counts.keys()),
                "users_with_progress": list(progress_course_counts.keys())
            }
        }
        
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }

@router.get("/api/debug/simulate-course-creation/{user_id}")
async def simulate_course_creation(user_id: str):
    """Simulate creating a course for testing"""
    try:
        from services.course_service import create_course_from_data
        import time
        import uuid
        
        # Create a simple test course
        test_course_data = {
            "course_title": f"Test Course {int(time.time())}",
            "sections": [
                {
                    "section_title": "Test Section 1",
                    "subsections": [
                        {
                            "title": "Test Subsection 1.1",
                            "content": "This is test content for debugging purposes.",
                            "quiz": [
                                {
                                    "question": "What is this?",
                                    "options": ["A test", "Real content", "A bug", "Magic"],
                                    "answer": "A test",
                                    "explanations": {
                                        "A test": "Correct - this is a test course",
                                        "Real content": "No, this is just a test",
                                        "A bug": "No, this is intentional",
                                        "Magic": "No, this is just code"
                                    }
                                }
                            ],
                            "flashcards": [
                                {
                                    "term": "Test Course",
                                    "definition": "A course created for debugging and testing purposes"
                                }
                            ]
                        }
                    ]
                }
            ]
        }
        
        # Create the course
        course_id = create_course_from_data(test_course_data, user_id)
        
        # Verify it was created
        user_courses = get_user_courses(user_id)
        created_course = user_courses.get("courses", {}).get(course_id)
        
        return {
            "status": "success",
            "message": "Test course created successfully",
            "course_id": course_id,
            "user_id": user_id,
            "created_course": created_course,
            "user_total_courses": len(user_courses.get("courses", {}))
        }
        
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc()
        }

@router.get("/api/debug/full-flow-test")
async def full_flow_test(user: dict = Depends(require_auth)):
    """Test the complete flow: auth -> get courses -> create course -> get courses again"""
    try:
        user_id = user["user_id"]
        
        # Step 1: Get initial course count
        initial_courses = get_user_courses(user_id)
        initial_count = len(initial_courses.get("courses", {}))
        
        # Step 2: Create a test course
        from services.course_service import create_course_from_data
        import time
        
        test_course_data = {
            "course_title": f"Full Flow Test Course {int(time.time())}",
            "sections": [
                {
                    "section_title": "Test Section",
                    "subsections": [
                        {
                            "title": "Test Subsection",
                            "content": "Full flow test content",
                            "quiz": [],
                            "flashcards": []
                        }
                    ]
                }
            ]
        }
        
        course_id = create_course_from_data(test_course_data, user_id)
        
        # Step 3: Verify the course was created
        final_courses = get_user_courses(user_id)
        final_count = len(final_courses.get("courses", {}))
        
        # Step 4: Get the created course
        created_course = final_courses.get("courses", {}).get(course_id)
        
        return {
            "status": "success",
            "message": "Full flow test completed successfully",
            "test_results": {
                "authenticated_user": user,
                "initial_course_count": initial_count,
                "final_course_count": final_count,
                "courses_added": final_count - initial_count,
                "created_course_id": course_id,
                "created_course_exists": created_course is not None,
                "created_course_title": created_course.get("title") if created_course else None
            }
        }
        
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
            "user": user if 'user' in locals() else None
        }

@router.get("/api/debug/verify-user-courses")
async def verify_user_courses(user: dict = Depends(require_auth)):
    """Verify that all courses belong to the authenticated user"""
    try:
        user_id = user["user_id"]
        
        # Get user courses through the API
        user_courses = get_user_courses(user_id)
        courses = user_courses.get("courses", {})
        
        # Also check raw database
        all_courses_data = load_courses()
        all_courses = all_courses_data.get("courses", {})
        
        # Find courses that should belong to this user vs actually do
        user_courses_in_db = {}
        other_user_courses = {}
        
        for course_id, course_data in all_courses.items():
            course_user_id = course_data.get("user_id", "unknown")
            if course_user_id == user_id:
                user_courses_in_db[course_id] = {
                    "title": course_data.get("title", "No title"),
                    "created_at": course_data.get("created_at", "Unknown"),
                    "user_id": course_user_id
                }
            else:
                other_user_courses[course_id] = {
                    "title": course_data.get("title", "No title"),
                    "user_id": course_user_id
                }
        
        return {
            "status": "success",
            "current_user": user,
            "verification": {
                "courses_returned_by_api": len(courses),
                "courses_in_db_for_user": len(user_courses_in_db),
                "courses_for_other_users": len(other_user_courses),
                "match": len(courses) == len(user_courses_in_db)
            },
            "user_courses": list(user_courses_in_db.values()),
            "other_users_courses": list(other_user_courses.values())[:5]  # Limit output
        }
        
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }

@router.get("/api/debug/watch-course-count")
async def watch_course_count(user: dict = Depends(require_auth)):
    """Get current course count for monitoring changes"""
    try:
        user_id = user["user_id"]
        user_courses = get_user_courses(user_id)
        courses = user_courses.get("courses", {})
        
        return {
            "status": "success",
            "user_id": user_id,
            "course_count": len(courses),
            "timestamp": time.time(),
            "course_summaries": [
                {
                    "id": course_id,
                    "title": course_data.get("title", "No title"),
                    "created_at": course_data.get("created_at", "Unknown")
                }
                for course_id, course_data in courses.items()
            ]
        }
        
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }

@router.delete("/api/debug/cleanup-test-courses")
async def cleanup_test_courses(user: dict = Depends(require_auth)):
    """Clean up any test courses created during debugging"""
    try:
        user_id = user["user_id"]
        user_courses = get_user_courses(user_id)
        courses = user_courses.get("courses", {})
        
        # Find test courses
        test_courses = []
        for course_id, course_data in courses.items():
            title = course_data.get("title", "")
            if "Test Course" in title or "Full Flow Test" in title:
                test_courses.append((course_id, title))
        
        # Delete test courses
        if test_courses:
            from services.progress_service import delete_user_course
            deleted_courses = []
            
            for course_id, title in test_courses:
                success = delete_user_course(user_id, course_id)
                if success:
                    deleted_courses.append((course_id, title))
        
            return {
                "status": "success",
                "message": f"Cleaned up {len(deleted_courses)} test courses",
                "deleted_courses": deleted_courses
            }
        else:
            return {
                "status": "success",
                "message": "No test courses found to clean up"
            }
            
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }