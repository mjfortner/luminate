import time
import json
import uuid
import threading
from typing import Optional, Dict, Any
from config.settings import RATE_LIMIT_CONFIG

# Progress tracking for Server-Sent Events (SSE)
progress_states = {}
progress_tasks = {}  # Track asyncio tasks for cancellation
progress_lock = threading.Lock()
PROGRESS_TTL = RATE_LIMIT_CONFIG["ttl"]  # seconds (10 min)

def set_progress(progress_id: str, percent: int, phase: str, error: Optional[str] = None):
    with progress_lock:
        # Preserve cancellation flag if it exists
        existing = progress_states.get(progress_id, {})
        progress_states[progress_id] = {
            "percent": max(0, min(100, percent)),
            "phase": phase,
            "error": error,
            "cancelled": existing.get("cancelled", False),
            "timestamp": time.time()
        }

def get_progress(progress_id: str):
    with progress_lock:
        progress = progress_states.get(progress_id)
        
        # If progress state doesn't exist but there's an active task, recreate progress state
        if progress is None and progress_id in progress_tasks:
            task = progress_tasks[progress_id]
            if not task.done():
                # Recreate progress state for active task
                progress_states[progress_id] = {
                    "percent": 50,  # Assume 50% since we don't know exact progress
                    "phase": "Reconnecting to course generation...",
                    "error": None,
                    "cancelled": False,
                    "timestamp": time.time()
                }
                return progress_states[progress_id]
        
        return progress

def cleanup_progress(progress_id: str):
    with progress_lock:
        if progress_id in progress_states:
            del progress_states[progress_id]

def cleanup_expired_progress():
    now = time.time()
    with progress_lock:
        expired = []
        for pid, v in progress_states.items():
            # Don't expire progress if there's still an active task running
            if pid in progress_tasks and not progress_tasks[pid].done():
                # Update timestamp to prevent expiry while task is active
                v["timestamp"] = now
                continue
            
            if now - v.get("timestamp", 0) > PROGRESS_TTL:
                expired.append(pid)
        
        for pid in expired:
            del progress_states[pid]

def cancel_progress(progress_id: str):
    """Cancel progress tracking and associated task"""
    with progress_lock:
        if progress_id in progress_states:
            progress_states[progress_id]["cancelled"] = True
            progress_states[progress_id]["phase"] = "Cancelled"
            progress_states[progress_id]["error"] = "Generation cancelled by user"
        
        # Cancel the associated asyncio task if it exists
        if progress_id in progress_tasks:
            task = progress_tasks[progress_id]
            if not task.done():
                task.cancel()
                print(f"🛑 Cancelled task for progress {progress_id}")
            del progress_tasks[progress_id]

def is_cancelled(progress_id: str) -> bool:
    """Check if progress has been cancelled"""
    with progress_lock:
        progress = progress_states.get(progress_id, {})
        return progress.get("cancelled", False)

def register_task(progress_id: str, task):
    """Register an asyncio task for cancellation"""
    with progress_lock:
        progress_tasks[progress_id] = task

def cleanup_task(progress_id: str):
    """Clean up task tracking"""
    with progress_lock:
        if progress_id in progress_tasks:
            del progress_tasks[progress_id]

def init_progress() -> str:
    """Initialize progress tracking and return progress_id"""
    progress_id = f"progress_{uuid.uuid4().hex[:8]}"
    set_progress(progress_id, 0, "Initializing course generation...")
    return progress_id

def is_task_active(progress_id: str) -> bool:
    """Check if there's an active task for the given progress_id"""
    with progress_lock:
        if progress_id in progress_tasks:
            task = progress_tasks[progress_id]
            return not task.done()
        return False