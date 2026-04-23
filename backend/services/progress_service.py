import os
import json
from datetime import datetime
from typing import Dict, List, Any, Optional

from config.settings import COURSES_FILE, USER_PROGRESS_FILE
from services.supabase_service import supabase_service

# Flag to control whether to use Supabase or JSON files
USE_SUPABASE = os.getenv("USE_SUPABASE", "true").lower() == "true"

def load_courses() -> Dict[str, Any]:
    """Load courses from JSON file"""
    if os.path.exists(COURSES_FILE):
        try:
            with open(COURSES_FILE, 'r') as f:
                data = json.load(f)
                # Migrate old format if needed
                if "courses" in data and isinstance(data["courses"], dict):
                    # Check if any course lacks user_id (old format)
                    needs_migration = any(
                        "user_id" not in course_data 
                        for course_data in data["courses"].values() 
                        if isinstance(course_data, dict)
                    )
                    if needs_migration:
                        print("🔄 Migrating courses to user-based format...")
                        # Assign old courses to a default user for backwards compatibility
                        for course_id, course_data in data["courses"].items():
                            if isinstance(course_data, dict) and "user_id" not in course_data:
                                course_data["user_id"] = "default_user"
                        save_courses(data)
                return data
        except Exception as e:
            print(f"❌ Error loading courses: {e}")
    return {"courses": {}}

def save_courses(courses_data: Dict[str, Any]):
    """Save courses to JSON file"""
    try:
        with open(COURSES_FILE, 'w') as f:
            json.dump(courses_data, f, indent=2)
        print(f"✅ Saved courses to {COURSES_FILE}")
    except Exception as e:
        print(f"❌ Error saving courses: {e}")

def load_user_progress() -> Dict[str, Any]:
    """Load user progress from JSON file"""
    if os.path.exists(USER_PROGRESS_FILE):
        try:
            with open(USER_PROGRESS_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"❌ Error loading user progress: {e}")
    return {"users": {}}

def save_user_progress(progress_data: Dict[str, Any]):
    """Save user progress to JSON file"""
    try:
        with open(USER_PROGRESS_FILE, 'w') as f:
            json.dump(progress_data, f, indent=2)
        print(f"✅ Saved user progress to {USER_PROGRESS_FILE}")
    except Exception as e:
        print(f"❌ Error saving user progress: {e}")

async def get_user_courses_async(user_id: str, jwt: Optional[str] = None) -> Dict[str, Any]:
    """Get courses belonging to a specific user (async version)"""
    if USE_SUPABASE:
        try:
            result = await supabase_service.get_user_courses(user_id, jwt=jwt)
            print(f"✅ Courses fetched from Supabase for user {user_id}")
            return result
        except Exception as e:
            print(f"❌ Supabase error, falling back to JSON: {e}")
            # Fallback to JSON
    
    all_courses = load_courses()
    user_courses = {}
    
    for course_id, course_data in all_courses.get("courses", {}).items():
        if isinstance(course_data, dict) and course_data.get("user_id") == user_id:
            user_courses[course_id] = course_data
    
    return {"courses": user_courses}

def get_user_courses(user_id: str) -> Dict[str, Any]:
    """Get courses belonging to a specific user (sync version for compatibility)"""
    all_courses = load_courses()
    user_courses = {}
    
    for course_id, course_data in all_courses.get("courses", {}).items():
        if isinstance(course_data, dict) and course_data.get("user_id") == user_id:
            user_courses[course_id] = course_data
    
    return {"courses": user_courses}

def get_user_course(user_id: str, course_id: str) -> Optional[Dict[str, Any]]:
    """Get a specific course belonging to a user"""
    if USE_SUPABASE:
        try:
            import asyncio
            return asyncio.run(supabase_service.get_user_course(user_id, course_id))
        except Exception as e:
            print(f"❌ Supabase error, falling back to JSON: {e}")
            # Fallback to JSON
    
    all_courses = load_courses()
    course_data = all_courses.get("courses", {}).get(course_id)
    
    if not course_data:
        return None
    
    if isinstance(course_data, dict) and course_data.get("user_id") == user_id:
        return course_data
    
    return None

async def count_user_courses_async(user_id: str, jwt: Optional[str] = None) -> int:
    """Count courses belonging to a user (for quota enforcement)"""
    if USE_SUPABASE:
        try:
            return await supabase_service.count_user_courses(user_id, jwt=jwt)
        except Exception as e:
            print(f"❌ Supabase error counting courses, falling back to JSON: {e}")
    user_courses = (await get_user_courses_async(user_id, jwt=jwt)).get("courses", {})
    return len(user_courses)


async def get_gallery_courses_async(jwt: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return anonymized metadata for all courses (shared tester gallery)"""
    if USE_SUPABASE:
        try:
            return await supabase_service.get_gallery_courses(jwt=jwt)
        except Exception as e:
            print(f"❌ Supabase error loading gallery, falling back to JSON: {e}")
    all_courses = load_courses().get("courses", {})
    return [
        {
            "id": c["id"],
            "title": c.get("title", "Untitled"),
            "created_at": c.get("created_at"),
            "sections_count": c.get("sections_count", 0),
            "subsections_count": c.get("subsections_count", 0),
        }
        for c in all_courses.values()
        if isinstance(c, dict)
    ]


async def get_course_by_id_async(course_id: str, jwt: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Get any course by ID regardless of owner (gallery reads)"""
    if USE_SUPABASE:
        try:
            return await supabase_service.get_course_by_id(course_id, jwt=jwt)
        except Exception as e:
            print(f"❌ Supabase error fetching course, falling back to JSON: {e}")
    all_courses = load_courses().get("courses", {})
    return all_courses.get(course_id)


async def get_user_course_async(user_id: str, course_id: str, jwt: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Get a specific course belonging to a user (async version)"""
    if USE_SUPABASE:
        try:
            course = await supabase_service.get_user_course(user_id, course_id, jwt=jwt)
            print(f"✅ Course {course_id} fetched from Supabase for user {user_id}")
            return course
        except Exception as e:
            print(f"❌ Supabase error, falling back to JSON: {e}")
            # Fallback to JSON
    
    all_courses = load_courses()
    course_data = all_courses.get("courses", {}).get(course_id)
    
    if not course_data:
        return None
    
    if isinstance(course_data, dict) and course_data.get("user_id") == user_id:
        return course_data
    
    return None

def create_user_course(user_id: str, course_data: Dict[str, Any]) -> str:
    """Create a new course for a user"""
    # Ensure user_id is set
    course_data["user_id"] = user_id
    
    # Load existing courses
    all_courses = load_courses()
    
    # Add the new course
    course_id = course_data["id"]
    all_courses["courses"][course_id] = course_data
    
    # Save updated courses
    save_courses(all_courses)
    
    return course_id


def update_user_course(user_id: str, course_id: str, updates: Dict[str, Any]) -> bool:
    """Update a course belonging to a user"""
    all_courses = load_courses()
    course_data = all_courses.get("courses", {}).get(course_id)
    
    if not course_data or course_data.get("user_id") != user_id:
        return False
    
    # Apply updates, handling nested data updates
    for key, value in updates.items():
        if key == "data.course_title" and "data" in course_data and course_data["data"]:
            # Special handling for nested course title update
            course_data["data"]["course_title"] = value
        else:
            # Regular update
            course_data[key] = value
    
    # Save changes
    save_courses(all_courses)
    return True

async def update_user_course_async(user_id: str, course_id: str, updates: Dict[str, Any], jwt: Optional[str] = None) -> bool:
    """Update a course belonging to a user (async version)"""
    if USE_SUPABASE:
        try:
            return await supabase_service.update_user_course(user_id, course_id, updates, jwt=jwt)
        except Exception as e:
            print(f"❌ Supabase error, falling back to JSON: {e}")
            # Fallback to JSON
            
    all_courses = load_courses()
    course_data = all_courses.get("courses", {}).get(course_id)
    
    if not course_data or course_data.get("user_id") != user_id:
        return False
    
    # Apply updates, handling nested data updates
    for key, value in updates.items():
        if key == "data.course_title" and "data" in course_data and course_data["data"]:
            # Special handling for nested course title update
            course_data["data"]["course_title"] = value
        else:
            # Regular update
            course_data[key] = value
    
    # Save changes
    save_courses(all_courses)
    return True


def delete_user_course(user_id: str, course_id: str) -> bool:
    """Delete a course belonging to a user"""
    all_courses = load_courses()
    course_data = all_courses.get("courses", {}).get(course_id)
    
    if not course_data or course_data.get("user_id") != user_id:
        return False
    
    # Delete the course
    del all_courses["courses"][course_id]
    
    # Save changes
    save_courses(all_courses)
    return True

async def delete_user_course_async(user_id: str, course_id: str, jwt: Optional[str] = None) -> bool:
    """Delete a course belonging to a user (async version)"""
    if USE_SUPABASE:
        try:
            return await supabase_service.delete_user_course(user_id, course_id, jwt=jwt)
        except Exception as e:
            print(f"❌ Supabase error, falling back to JSON: {e}")
            # Fallback to JSON

    all_courses = load_courses()
    course_data = all_courses.get("courses", {}).get(course_id)
    
    if not course_data or course_data.get("user_id") != user_id:
        return False
    
    # Delete the course
    del all_courses["courses"][course_id]
    
    # Save changes
    save_courses(all_courses)
    return True

def calculate_subsection_competency(quiz_results: List[Dict[str, Any]]) -> float:
    """Calculate competency score for a subsection based on quiz results"""
    if not quiz_results:
        return 0.0
    
    correct_answers = sum(1 for result in quiz_results if result.get("is_correct", False))
    total_questions = len(quiz_results)
    
    return (correct_answers / total_questions) * 100.0 if total_questions > 0 else 0.0

def calculate_section_competency(subsection_scores: List[float], total_subsections: int = 0) -> float:
    """Calculate competency score for a section based on subsection scores"""
    if total_subsections == 0:
        return 0.0
    
    # If we have fewer scores than total subsections, pad with zeros
    while len(subsection_scores) < total_subsections:
        subsection_scores.append(0.0)
    
    return sum(subsection_scores) / total_subsections

def calculate_course_competency(section_scores: List[float], total_sections: int = 0) -> float:
    """Calculate competency score for the entire course based on section scores"""
    if total_sections == 0:
        return 0.0
    
    # If we have fewer scores than total sections, pad with zeros
    while len(section_scores) < total_sections:
        section_scores.append(0.0)
    
    return sum(section_scores) / total_sections

def update_quiz_progress(user_id: str, course_id: str, section_idx: int, subsection_idx: int, quiz_results: List[Dict[str, Any]]):
    """Update user's quiz progress for a specific subsection"""
    print(f"🔄 Updating quiz progress...")
    print(f"  User ID: {user_id}")
    print(f"  Course ID: {course_id}")
    print(f"  Section: {section_idx}")
    print(f"  Subsection: {subsection_idx}")
    print(f"  Quiz results: {quiz_results}")
    
    if USE_SUPABASE:
        try:
            import asyncio
            result = asyncio.run(supabase_service.update_quiz_progress(user_id, course_id, section_idx, subsection_idx, quiz_results))
            print(f"✅ Quiz progress updated in Supabase")
            return result
        except Exception as e:
            print(f"❌ Supabase error updating quiz progress, falling back to JSON: {e}")
            # Fallback to JSON
    
    progress_data = load_user_progress()
    print(f"  Loaded progress data: {progress_data}")
    
    # Initialize user if not exists
    if user_id not in progress_data["users"]:
        progress_data["users"][user_id] = {"courses": {}}
        print(f"  Created new user: {user_id}")
    
    # Initialize course if not exists
    if course_id not in progress_data["users"][user_id]["courses"]:
        progress_data["users"][user_id]["courses"][course_id] = {
            "sections": {},
            "last_updated": datetime.now().isoformat()
        }
        print(f"  Created new course: {course_id}")
    
    # Initialize section if not exists
    if str(section_idx) not in progress_data["users"][user_id]["courses"][course_id]["sections"]:
        progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)] = {
            "subsections": {},
            "competency_score": 0.0
        }
        print(f"  Created new section: {section_idx}")
    
    # Update subsection progress
    subsection_key = str(subsection_idx)
    subsection_competency = calculate_subsection_competency(quiz_results)
    print(f"  Calculated subsection competency: {subsection_competency}")
    
    progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)]["subsections"][subsection_key] = {
        "quiz_results": quiz_results,
        "competency_score": subsection_competency,
        "last_updated": datetime.now().isoformat()
    }
    
    # Recalculate section competency
    section = progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)]
    
    # Get total subsections for this section from course data
    courses_data = load_courses()
    total_subsections = 0
    if course_id in courses_data["courses"]:
        course_data = courses_data["courses"][course_id]["data"]
        if section_idx < len(course_data["sections"]):
            total_subsections = len(course_data["sections"][section_idx]["subsections"])
    
    # Create a list of all subsection scores, with 0.0 for uncompleted ones
    all_subsection_scores = [0.0] * total_subsections
    for subsection_key, subsection_data in section["subsections"].items():
        subsection_idx = int(subsection_key)
        if subsection_idx < total_subsections:
            all_subsection_scores[subsection_idx] = subsection_data["competency_score"]
    
    section["competency_score"] = calculate_section_competency(all_subsection_scores, total_subsections)
    print(f"  Calculated section competency: {section['competency_score']} (total subsections: {total_subsections}, scores: {all_subsection_scores})")
    
    # Recalculate course competency
    course = progress_data["users"][user_id]["courses"][course_id]
    
    # Get total sections for this course
    total_sections = 0
    if course_id in courses_data["courses"]:
        course_data = courses_data["courses"][course_id]["data"]
        total_sections = len(course_data["sections"])
    
    # Create a list of all section scores, with 0.0 for uncompleted ones
    all_section_scores = [0.0] * total_sections
    for section_key, section_data in course["sections"].items():
        section_idx = int(section_key)
        if section_idx < total_sections:
            all_section_scores[section_idx] = section_data["competency_score"]
    
    course["competency_score"] = calculate_course_competency(all_section_scores, total_sections)
    print(f"  Calculated course competency: {course['competency_score']} (total sections: {total_sections}, scores: {all_section_scores})")
    
    # Update last updated timestamp
    course["last_updated"] = datetime.now().isoformat()
    
    save_user_progress(progress_data)
    print(f"  Progress saved successfully")
    
    return progress_data["users"][user_id]["courses"][course_id]

async def update_quiz_progress_async(user_id: str, course_id: str, section_idx: int, subsection_idx: int, quiz_results: List[Dict[str, Any]]):
    """Update user's quiz progress for a specific subsection (async version)"""
    print(f"🔄 Updating quiz progress...")
    print(f"  User ID: {user_id}")
    print(f"  Course ID: {course_id}")
    print(f"  Section: {section_idx}")
    print(f"  Subsection: {subsection_idx}")
    print(f"  Quiz results: {quiz_results}")
    
    if USE_SUPABASE:
        try:
            result = await supabase_service.update_quiz_progress(user_id, course_id, section_idx, subsection_idx, quiz_results)
            print(f"✅ Quiz progress updated in Supabase")
            return result
        except Exception as e:
            print(f"❌ Supabase error updating quiz progress, falling back to JSON: {e}")
            # Fallback to JSON
    
    progress_data = load_user_progress()
    print(f"  Loaded progress data: {progress_data}")
    
    # Initialize user if not exists
    if user_id not in progress_data["users"]:
        progress_data["users"][user_id] = {"courses": {}}
        print(f"  Created new user: {user_id}")
    
    # Initialize course if not exists
    if course_id not in progress_data["users"][user_id]["courses"]:
        progress_data["users"][user_id]["courses"][course_id] = {
            "sections": {},
            "last_updated": datetime.now().isoformat()
        }
        print(f"  Created new course: {course_id}")
    
    # Initialize section if not exists
    if str(section_idx) not in progress_data["users"][user_id]["courses"][course_id]["sections"]:
        progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)] = {
            "subsections": {},
            "competency_score": 0.0
        }
        print(f"  Created new section: {section_idx}")
    
    # Update subsection progress
    subsection_key = str(subsection_idx)
    subsection_competency = calculate_subsection_competency(quiz_results)
    print(f"  Calculated subsection competency: {subsection_competency}")
    
    progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)]["subsections"][subsection_key] = {
        "quiz_results": quiz_results,
        "competency_score": subsection_competency,
        "last_updated": datetime.now().isoformat()
    }
    
    # Recalculate section competency
    section = progress_data["users"][user_id]["courses"][course_id]["sections"][str(section_idx)]
    
    # Get total subsections for this section from course data
    courses_data = load_courses()
    total_subsections = 0
    if course_id in courses_data["courses"]:
        course_data = courses_data["courses"][course_id]["data"]
        if section_idx < len(course_data["sections"]):
            total_subsections = len(course_data["sections"][section_idx]["subsections"])
    
    # Create a list of all subsection scores, with 0.0 for uncompleted ones
    all_subsection_scores = [0.0] * total_subsections
    for subsection_key, subsection_data in section["subsections"].items():
        subsection_idx = int(subsection_key)
        if subsection_idx < total_subsections:
            all_subsection_scores[subsection_idx] = subsection_data["competency_score"]
    
    section["competency_score"] = calculate_section_competency(all_subsection_scores, total_subsections)
    print(f"  Calculated section competency: {section['competency_score']} (total subsections: {total_subsections}, scores: {all_subsection_scores})")
    
    # Recalculate course competency
    course = progress_data["users"][user_id]["courses"][course_id]
    
    # Get total sections for this course
    total_sections = 0
    if course_id in courses_data["courses"]:
        course_data = courses_data["courses"][course_id]["data"]
        total_sections = len(course_data["sections"])
    
    # Create a list of all section scores, with 0.0 for uncompleted ones
    all_section_scores = [0.0] * total_sections
    for section_key, section_data in course["sections"].items():
        section_idx = int(section_key)
        if section_idx < total_sections:
            all_section_scores[section_idx] = section_data["competency_score"]
    
    course["competency_score"] = calculate_course_competency(all_section_scores, total_sections)
    print(f"  Calculated course competency: {course['competency_score']} (total sections: {total_sections}, scores: {all_section_scores})")
    
    # Update last updated timestamp
    course["last_updated"] = datetime.now().isoformat()
    
    save_user_progress(progress_data)
    print(f"  Progress saved successfully")
    
    return progress_data["users"][user_id]["courses"][course_id]

def get_user_course_progress(user_id: str, course_id: str) -> Dict[str, Any]:
    """Get user's progress for a specific course"""
    if USE_SUPABASE:
        try:
            import asyncio
            return asyncio.run(supabase_service.get_user_course_progress(user_id, course_id))
        except Exception as e:
            print(f"❌ Supabase error getting course progress, falling back to JSON: {e}")
            # Fallback to JSON
    
    progress_data = load_user_progress()
    
    if user_id not in progress_data["users"]:
        return {"sections": {}, "competency_score": 0.0, "last_updated": None}
    
    if course_id not in progress_data["users"][user_id]["courses"]:
        return {"sections": {}, "competency_score": 0.0, "last_updated": None}
    
    return progress_data["users"][user_id]["courses"][course_id]

async def get_user_course_progress_async(user_id: str, course_id: str) -> Dict[str, Any]:
    """Get user's progress for a specific course (async version)"""
    if USE_SUPABASE:
        try:
            return await supabase_service.get_user_course_progress(user_id, course_id)
        except Exception as e:
            print(f"❌ Supabase error getting course progress, falling back to JSON: {e}")
            # Fallback to JSON
    
    progress_data = load_user_progress()
    
    if user_id not in progress_data["users"]:
        return {"sections": {}, "competency_score": 0.0, "last_updated": None}
    
    if course_id not in progress_data["users"][user_id]["courses"]:
        return {"sections": {}, "competency_score": 0.0, "last_updated": None}
    
    return progress_data["users"][user_id]["courses"][course_id]


def get_user_subsection_progress(user_id: str, course_id: str, section_idx: int, subsection_idx: int) -> Dict[str, Any]:
    """Get user's progress for a specific subsection"""
    if USE_SUPABASE:
        try:
            import asyncio
            return asyncio.run(supabase_service.get_user_subsection_progress(user_id, course_id, section_idx, subsection_idx))
        except Exception as e:
            print(f"❌ Supabase error getting subsection progress, falling back to JSON: {e}")
            # Fallback to JSON
    
    course_progress = get_user_course_progress(user_id, course_id)
    
    section_key = str(section_idx)
    subsection_key = str(subsection_idx)
    
    if section_key not in course_progress["sections"]:
        return {"quiz_results": [], "competency_score": 0.0, "last_updated": None}
    
    if subsection_key not in course_progress["sections"][section_key]["subsections"]:
        return {"quiz_results": [], "competency_score": 0.0, "last_updated": None}
    
    return course_progress["sections"][section_key]["subsections"][subsection_key]

async def get_user_subsection_progress_async(user_id: str, course_id: str, section_idx: int, subsection_idx: int) -> Dict[str, Any]:
    """Get user's progress for a specific subsection (async version)"""
    if USE_SUPABASE:
        try:
            return await supabase_service.get_user_subsection_progress(user_id, course_id, section_idx, subsection_idx)
        except Exception as e:
            print(f"❌ Supabase error getting subsection progress, falling back to JSON: {e}")
            # Fallback to JSON
    
    course_progress = await get_user_course_progress_async(user_id, course_id)
    
    section_key = str(section_idx)
    subsection_key = str(subsection_idx)
    
    if section_key not in course_progress["sections"]:
        return {"quiz_results": [], "competency_score": 0.0, "last_updated": None}
    
    if subsection_key not in course_progress["sections"][section_key]["subsections"]:
        return {"quiz_results": [], "competency_score": 0.0, "last_updated": None}
    
    return course_progress["sections"][section_key]["subsections"][subsection_key]

async def add_course_async(course_id: str, course_data: Dict[str, Any], user_id: str = "default_user", jwt: Optional[str] = None):
    """Add a new course to storage (async version)"""
    if USE_SUPABASE:
        try:
            result = await supabase_service.create_course(course_id, course_data, user_id, jwt=jwt)
            print(f"✅ Course {course_id} created in Supabase for user {user_id}")
            return result
        except Exception as e:
            print(f"❌ Supabase error creating course, falling back to JSON: {e}")
            # Fallback to JSON
    
    courses_data = load_courses()
    course_record = {
        "id": course_id,
        "title": course_data.get("course_title", "Untitled Course"),
        "created_at": datetime.now().isoformat(),
        "sections_count": len(course_data.get("sections", [])),
        "subsections_count": sum(len(s.get("subsections", [])) for s in course_data.get("sections", [])),
        "user_id": user_id,  # Associate with user
        "data": course_data
    }
    courses_data["courses"][course_id] = course_record
    save_courses(courses_data)
    return course_record

def add_course(course_id: str, course_data: Dict[str, Any], user_id: str = "default_user"):
    """Add a new course to storage (sync version for compatibility)"""
    courses_data = load_courses()
    course_record = {
        "id": course_id,
        "title": course_data.get("course_title", "Untitled Course"),
        "created_at": datetime.now().isoformat(),
        "sections_count": len(course_data.get("sections", [])),
        "subsections_count": sum(len(s.get("subsections", [])) for s in course_data.get("sections", [])),
        "user_id": user_id,  # Associate with user
        "data": course_data
    }
    courses_data["courses"][course_id] = course_record
    save_courses(courses_data)
    return course_record