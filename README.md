# Alcovia Agent Tools API

## Project Overview

A secure backend service that exposes eight structured tools to AI agents operating within the Alcovia coaching platform. The service manages student academic roadmaps, coaching sessions, progress tracking, FAQ search, and several write actions (session rescheduling, escalations, feedback). Every request is authenticated and authorized before data is returned or modified.

## Technology Stack

- **Python 3.12+** – runtime
- **FastAPI** – web framework and routing
- **Pydantic v2** – request validation and schema enforcement
- **Uvicorn** – ASGI server
- **Pytest + HTTPX** – test suite via FastAPI TestClient

## Installation

```bash
pip install -r requirements.txt
```

## Running the Server

```bash
uvicorn app.main:app --reload
```

The service starts on `http://127.0.0.1:8000`.

## Running Tests

```bash
pytest tests/ -v
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness check |
| GET | `/tools` | Tool registry for AI model consumption |
| POST | `/tools/list_students` | List authorized students |
| POST | `/tools/get_roadmap` | Retrieve a student's roadmap |
| POST | `/tools/list_sessions` | List coaching sessions |
| POST | `/tools/get_progress` | Retrieve progress logs |
| POST | `/tools/search_faqs` | Search the FAQ knowledge base |
| POST | `/tools/reschedule_session` | Reschedule an upcoming session |
| POST | `/tools/escalate_to_coach` | Create a coach escalation |
| POST | `/tools/log_feedback` | Record feedback |
| POST | `/reset` | Restore original data (test harness) |

All tool endpoints share the envelope: `{ caller_id, role, args }`.

## Dataset Findings

- **10 students** (ST001–ST010). ST010 has no assigned coach.
- **10 parents**. P001 (Sandra) is linked to two students: ST001 and ST010.
- **3 coaches** (C001–C003), each with 3 assigned students.
- **9 roadmaps** – ST010 has no roadmap (edge case tested).
- **22 sessions** across all students. SES008 (2026-12-18T09:00:00Z) is in the past relative to the reference time 10:00:00Z on the same day, confirming that datetime comparison (not stored status) determines past/upcoming.
- **23 progress log entries** across 9 students. ST010 has no progress logs.
- **12 FAQs** organized by category with tags for keyword search.

## Security Decisions

- **Identity verification**: `caller_id` is validated against the correct identity store for the claimed role before any request is processed. A student ID cannot be used with role=`parent`, and vice versa.
- **Role-based access**: teens see only themselves; parents see only explicitly linked students; coaches see only assigned students.
- **Privacy-first forbidden responses**: authorization is checked before confirming whether a resource exists, preventing enumeration of student IDs.
- **Centralized authorization**: a single `auth.py` module governs all access decisions, applied uniformly across all eight tools.
- **Action restrictions**: only parents and coaches may reschedule sessions (teens are excluded by conservative policy).
- **No data leakage**: sensitive fields (email, parent_ids, coach_id) are excluded from list responses.

## Assumptions

- **Who can reschedule**: parents and coaches only. Teens are excluded because session rescheduling affects the whole family and the coach; a unilateral teen action is considered unsafe.
- **Past vs. upcoming sessions**: determined by comparing `scheduled_datetime` to the reference time in `meta.json`. The stored `status` field is preserved but not used for temporal classification.
- **Scheduling conflicts**: a conflict exists when another session for the same student is already scheduled at the exact same ISO 8601 datetime.
- **Timezone handling**: all datetimes are normalized to UTC internally. Naive datetimes submitted by callers are treated as UTC.
- **FAQ relevance**: keyword scoring against question text, answer text, tags, and category. A minimum score threshold prevents unrelated FAQs from being returned. Stop words are excluded.
- **Missing records**: a student with no roadmap returns `not_found`. A student with no coach assignment causes `escalate_to_coach` to return `not_found`.
- **`POST /reset`**: intended for the test harness. It restores the original data directory files and clears `actions_log.jsonl`.
