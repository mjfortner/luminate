# Per-User Quota Implementation Plan

This document outlines the technical plan for implementing a per-user quota system to manage API token usage and ensure fair resource allocation among multiple concurrent users.

**Objective:** Prevent the "noisy neighbor" problem where a single user's high demand exhausts the global API rate limits, causing other users' jobs to fail. This system will enforce a token usage limit for each individual user.

## 1. Core Concept: Token-Based Rate Limiting

Instead of limiting the *number* of requests, we will limit the *number of output tokens* a user can consume within a specific time window. This directly maps to our primary constraint from Anthropic (90k output TPM).

- **Global Limit:** 90,000 output tokens per minute (TPM).
- **Proposed Per-User Limit:** 30,000 output TPM.
- **Mechanism:** Before executing a batch of LLM calls, the system will estimate the potential token cost. If the cost exceeds the user's remaining quota, the request will be paused or rejected. The user's quota will be debited after the calls complete.

## 2. Required Infrastructure & Libraries

### 2.1. Redis for State Management
- **Purpose:** We need a fast, centralized store to track the real-time token consumption of every active user.
- **Action:** Add Redis to the backend environment. For local development, this can be a Docker container. For production on GCP, we will use **Cloud Memorystore for Redis**.

### 2.2. `fastapi-limiter` Library
- **Purpose:** A robust library for implementing rate limiting in FastAPI. We will use it to manage our custom token-based logic.
- **Action:** Add `fastapi-limiter` and `redis` to the `backend/requirements.txt` file.

## 3. Implementation Steps

### Step 3.1: Backend Environment Setup
1.  **Update `requirements.txt`:** Add `redis` and `fastapi-limiter`.
2.  **Update `Dockerfile`:** Ensure Redis is installed or accessible if needed for the build environment.
3.  **Update `deploy.sh`:** Add steps to provision a Cloud Memorystore for Redis instance and pass its connection details (host and port) as environment variables to the backend service.

### Step 3.2: Application Code Modifications

1.  **Initialize `fastapi-limiter`:**
    - In `backend/app.py`, initialize the limiter with the Redis connection details. This will involve creating a connection pool on startup.

2.  **Create a Token Estimator Function:**
    - In `backend/services/llm_service.py`, create a function `estimate_token_cost(subsections) -> int`.
    - This function will take a list of subsections and return an estimated number of *output tokens* required to generate their content. A simple first-pass implementation can use a constant (e.g., 1,500 tokens per subsection).

3.  **Create a Custom Rate Limiting Dependency:**
    - In a new file, `backend/utils/rate_limiter.py`, we will define our custom dependency.
    - This dependency will:
        a. Extract the `user_id` from the JWT authentication token.
        b. Define a unique key for the user (e.g., `user_id:tokens`).
        c. Use the `fastapi-limiter` library to check the current usage for that key against the 30k TPM limit.

4.  **Integrate into the Course Generation Endpoint:**
    - In `backend/routes/course_routes.py`, the `generate-course` endpoint will be modified.
    - The core logic will be wrapped in a new function that is decorated with our custom rate limiter.

5.  **Refactor Course Generation Logic:**
    - The main course generation loop will be updated:
        a. Before processing a batch of subsections, call `estimate_token_cost()`.
        b. Use the rate limiter to check if the user has enough quota for the estimated cost.
        c. If the quota is insufficient, the API will return a `429 Too Many Requests` error with a clear message like, "You have exceeded your token limit. Please try again in a few moments."
        d. After a batch successfully completes, get the actual token usage from the API response (e.g., `response.usage.output_tokens`) and use the limiter to **increment** the user's usage count for their time window.

## 4. User Experience & Feedback

- **Error Handling:** The frontend needs to be updated to gracefully handle the new `429` error, displaying a user-friendly message.
- **Future Enhancement:** We can expose the user's current rate limit status (e.g., via a `/user/status` endpoint) so the UI could potentially show a warning like, "You are approaching your usage limit."

This implementation provides a robust, scalable, and fair system for managing concurrent users while protecting your API keys from excessive usage.
