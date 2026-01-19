import json
import asyncio
from typing import Dict, Any, List
from fastapi import APIRouter, Request, Form, HTTPException, Depends
from fastapi.responses import StreamingResponse

from services.progress_tracking import (
    get_progress, cleanup_expired_progress, cleanup_progress, init_progress, cancel_progress
)
from services.progress_service import update_quiz_progress, get_user_course_progress, get_user_subsection_progress
from middleware.auth_middleware import require_auth, optional_auth

router = APIRouter()

@router.get("/api/generate-course/progress/{progress_id}")
async def course_progress_sse(progress_id: str, request: Request):
    """SSE endpoint for course generation progress"""
    if not progress_id or not isinstance(progress_id, str):
        async def error_stream():
            yield f"event: error\ndata: {{\"error\": \"Invalid progress_id\"}}\n\n"
        return StreamingResponse(error_stream(), media_type="text/event-stream")
    
    async def event_stream():
        # Wait for progress to be initialized (up to 10 seconds)
        wait_time = 0
        max_wait = 10
        
        while wait_time < max_wait:
            cleanup_expired_progress()
            progress = get_progress(progress_id)
            if progress is not None:
                break
            await asyncio.sleep(0.5)
            wait_time += 0.5
        
        if progress is None:
            yield f"event: error\ndata: {{\"error\": \"Progress not found after waiting\"}}\n\n"
            return
        
        # Send initial progress
        data = {k: v for k, v in progress.items() if k != "timestamp"}
        yield f"data: {json.dumps(data)}\n\n"
        last_sent = progress.copy()
        
        # Continue streaming updates
        while True:
            if await request.is_disconnected():
                break
                
            await asyncio.sleep(0.5)
            cleanup_expired_progress()
            current_progress = get_progress(progress_id)
            
            if current_progress is None:
                yield f"event: error\ndata: {{\"error\": \"Progress expired\"}}\n\n"
                break
            
            if current_progress != last_sent:
                data = {k: v for k, v in current_progress.items() if k != "timestamp"}
                yield f"data: {json.dumps(data)}\n\n"
                last_sent = current_progress.copy()
            
            if current_progress.get("percent", 0) >= 100 or current_progress.get("error"):
                # Clean up after done/error
                cleanup_progress(progress_id)
                break
    
    return StreamingResponse(
        event_stream(), 
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Cache-Control"
        }
    )

@router.options("/api/generate-course/init-progress")
async def init_progress_options():
    """Handle OPTIONS preflight request for init-progress"""
    return {"message": "OK"}

@router.post("/api/generate-course/init-progress")
async def init_progress_endpoint():
    """Initialize progress tracking and return progress_id"""
    try:
        print("🔄 Initializing progress tracking...")
        progress_id = init_progress()
        print(f"✅ Progress initialized with ID: {progress_id}")
        return {"progress_id": progress_id}
    except Exception as e:
        print(f"❌ Error initializing progress: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to initialize progress: {str(e)}")

@router.post("/api/quiz-progress")
async def update_quiz_progress_endpoint(
    course_id: str = Form(...),
    section_idx: int = Form(...),
    subsection_idx: int = Form(...),
    quiz_results: str = Form(...),  # JSON string
    user: dict = Depends(require_auth)
):
    """Update user's quiz progress (authenticated)"""
    try:
        user_id = user["user_id"]
        
        # Parse the quiz results JSON string
        quiz_results_data = json.loads(quiz_results)
        
        # Update progress
        updated_progress = update_quiz_progress(
            user_id, course_id, section_idx, subsection_idx, quiz_results_data
        )
        
        return {
            "success": True,
            "message": "Quiz progress updated successfully",
            "progress": updated_progress
        }
    except json.JSONDecodeError:
        return {"success": False, "error": "Invalid JSON in quiz_results"}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.get("/api/user-progress/{course_id}")
async def get_user_progress_endpoint(course_id: str, user: dict = Depends(require_auth)):
    """Get user's progress for a specific course (authenticated)"""
    try:
        user_id = user["user_id"]
        progress = get_user_course_progress(user_id, course_id)
        return {"success": True, "progress": progress}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.get("/api/user-progress/{course_id}/{section_idx}/{subsection_idx}")
async def get_user_subsection_progress_endpoint(
    course_id: str, section_idx: int, subsection_idx: int, user: dict = Depends(require_auth)
):
    """Get user's progress for a specific subsection (authenticated)"""
    try:
        user_id = user["user_id"]
        progress = get_user_subsection_progress(user_id, course_id, section_idx, subsection_idx)
        return {"success": True, "progress": progress}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.post("/api/generate-course/cancel/{progress_id}")
async def cancel_generation_endpoint(progress_id: str, user: dict = Depends(require_auth)):
    """Cancel course generation (authenticated)"""
    try:
        user_id = user["user_id"]
        print(f"🔄 Cancelling course generation with ID: {progress_id} for user: {user_id}")
        cancel_progress(progress_id)
        print(f"✅ Course generation cancelled: {progress_id}")
        return {"message": "Generation cancelled successfully"}
    except Exception as e:
        print(f"❌ Error cancelling generation: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to cancel generation: {str(e)}")