"""
Alcovia AI Agent Backend – FastAPI entry point.

Endpoints:
  GET  /health        – liveness check
  GET  /tools         – tool registry for AI models
  POST /tools/{name}  – invoke a tool
  POST /reset         – restore original data (test harness use)
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app import data_store as ds
from app.errors import invalid_request, not_found, success, error_body
from app.schemas import ToolRequest
from app import tools as tool_handlers

app = FastAPI(
    title="Alcovia Agent Tools API",
    description="Secure backend service exposing coaching tools to AI agents.",
    version="1.0.0",
)

# Tool registry – used by GET /tools

TOOL_REGISTRY = [
    {
        "name": "list_students",
        "description": (
            "READ TOOL. Returns the list of students the authenticated caller is authorized to access. "
            "Call this tool when the user asks to see their students, children, or caseload. "
            "AUTHORIZATION: A teen (role='teen') receives only their own record. "
            "A parent (role='parent') receives only the students explicitly linked to their account. "
            "A coach (role='coach') receives only students assigned to them. "
            "NEVER infer which students a caller can access from context — always call this tool. "
            "An optional 'name' argument performs a case-insensitive partial name search, "
            "but it only searches within the caller's authorized students — it cannot reveal "
            "unauthorized students. "
            "If the caller asks about a student not in the returned list, do not assume access; "
            "that student is simply not accessible to them. "
            "Returns: { students: [ { student_id, name, grade } ] }."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "caller_id": {
                    "type": "string",
                    "description": "The ID of the caller. Must match the identity store for the given role."
                },
                "role": {
                    "type": "string",
                    "enum": ["teen", "parent", "coach"],
                    "description": "The role of the caller."
                },
                "args": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Optional. Partial, case-insensitive name filter. Only searches within authorized students."
                        }
                    },
                    "required": []
                }
            },
            "required": ["caller_id", "role", "args"]
        }
    },
    {
        "name": "get_roadmap",
        "description": (
            "READ TOOL. Returns the personalized roadmap (goals and milestones) for a specific student. "
            "Call this when the user asks about their plan, goals, milestones, or progress targets. "
            "REQUIRED: student_id must be provided. "
            "AUTHORIZATION: The caller must be authorized to access that student "
            "(same rules as list_students). Do not assume authorization from context. "
            "If the caller asks about a student they did not appear in list_students, "
            "do NOT call this tool for that student — it will be rejected. "
            "If a roadmap does not exist for the student, the tool returns a not_found error — "
            "do not invent roadmap contents. "
            "Returns: the full roadmap object including goals and milestones with their statuses."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "caller_id": {"type": "string"},
                "role": {"type": "string", "enum": ["teen", "parent", "coach"]},
                "args": {
                    "type": "object",
                    "properties": {
                        "student_id": {
                            "type": "string",
                            "description": "Required. The ID of the student whose roadmap to retrieve."
                        }
                    },
                    "required": ["student_id"]
                }
            },
            "required": ["caller_id", "role", "args"]
        }
    },
    {
        "name": "list_sessions",
        "description": (
            "READ TOOL. Returns coaching sessions for a specific student. "
            "Call this when the user asks about scheduled sessions, past meetings, or upcoming appointments. "
            "REQUIRED: student_id. "
            "OPTIONAL: status — filter by 'upcoming' (sessions after the reference time) "
            "or 'past' (sessions before or at the reference time). "
            "If status is omitted, all sessions are returned. "
            "IMPORTANT: Session timing is determined by the application reference clock (meta.json), "
            "NOT by the stored status field in the session record. A session marked 'scheduled' "
            "in the data may actually be in the past if its datetime has elapsed. "
            "AUTHORIZATION: Caller must have access to the student. "
            "Do not guess at session times — call this tool and use the returned scheduled_datetime. "
            "Sessions with malformed dates are excluded from results. "
            "Returns: { sessions: [ { session_id, student_id, coach_id, scheduled_datetime, "
            "status, type, duration_minutes, notes } ] } sorted by scheduled_datetime."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "caller_id": {"type": "string"},
                "role": {"type": "string", "enum": ["teen", "parent", "coach"]},
                "args": {
                    "type": "object",
                    "properties": {
                        "student_id": {
                            "type": "string",
                            "description": "Required. The student whose sessions to list."
                        },
                        "status": {
                            "type": "string",
                            "enum": ["upcoming", "past"],
                            "description": "Optional. 'upcoming' returns future sessions; 'past' returns past sessions."
                        }
                    },
                    "required": ["student_id"]
                }
            },
            "required": ["caller_id", "role", "args"]
        }
    },
    {
        "name": "get_progress",
        "description": (
            "READ TOOL. Returns progress log entries for a specific student, optionally filtered by date range. "
            "Call this when the user asks about a student's progress, achievements, or coaching notes. "
            "REQUIRED: student_id. "
            "OPTIONAL: 'from' and 'to' are date boundaries in YYYY-MM-DD format (both inclusive). "
            "Either or both boundaries may be omitted. "
            "If 'from' is later than 'to', the request is rejected — ask the user to correct the dates. "
            "AUTHORIZATION: Caller must have access to the student. "
            "Do not infer progress from other sources — only use this tool's returned data. "
            "Returns: { progress: [ { log_id, student_id, date, category, note, logged_by } ] } "
            "sorted by date ascending."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "caller_id": {"type": "string"},
                "role": {"type": "string", "enum": ["teen", "parent", "coach"]},
                "args": {
                    "type": "object",
                    "properties": {
                        "student_id": {
                            "type": "string",
                            "description": "Required. The student whose progress to retrieve."
                        },
                        "from": {
                            "type": "string",
                            "description": "Optional. Start date in YYYY-MM-DD format (inclusive)."
                        },
                        "to": {
                            "type": "string",
                            "description": "Optional. End date in YYYY-MM-DD format (inclusive)."
                        }
                    },
                    "required": ["student_id"]
                }
            },
            "required": ["caller_id", "role", "args"]
        }
    },
    {
        "name": "search_faqs",
        "description": (
            "READ TOOL. Searches the FAQ knowledge base for entries relevant to a query. "
            "Call this when the user asks a general question about how the platform works, "
            "policies, processes, or any topic that could be answered by an FAQ. "
            "REQUIRED: query — a natural language search string. "
            "The search uses keyword matching against FAQ questions, answers, tags, and categories. "
            "Only returns FAQs that match with sufficient confidence. "
            "If no FAQs match, returns an empty results list with a message — do NOT invent an answer. "
            "If the query is empty or contains only common stop words, the request is rejected. "
            "Do not use this tool to answer questions about a specific student's data "
            "(use the other tools for that). "
            "AUTHORIZATION: Any valid caller (teen, parent, or coach) may search FAQs. "
            "Returns: { results: [ { faq_id, question, answer, category, last_updated } ] } "
            "sorted by relevance. May include { message } field when no results are found."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "caller_id": {"type": "string"},
                "role": {"type": "string", "enum": ["teen", "parent", "coach"]},
                "args": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Required. The search query. Must be non-empty and contain meaningful words.",
                            "minLength": 1,
                            "maxLength": 500
                        }
                    },
                    "required": ["query"]
                }
            },
            "required": ["caller_id", "role", "args"]
        }
    },
    {
        "name": "reschedule_session",
        "description": (
            "ACTION TOOL. Reschedules an upcoming session to a new datetime. "
            "This tool modifies data — only call it when the user explicitly requests a reschedule "
            "and has confirmed the new time. Do NOT call it speculatively. "
            "REQUIRED: session_id (from list_sessions), new_datetime (ISO 8601 format, e.g. '2026-12-27T14:00:00Z'). "
            "AUTHORIZATION: Only parents and coaches may reschedule. Teens cannot reschedule sessions. "
            "The caller must be authorized to access the session's student. "
            "REJECTIONS: "
            "  - Sessions already in the past cannot be rescheduled. "
            "  - new_datetime must be in the future (after the application reference time). "
            "  - If another session for the same student is already at new_datetime, the request is rejected. "
            "  - A session_id from a different student cannot be accessed. "
            "If this tool returns ok=false, the session was NOT rescheduled. "
            "Do not claim success unless ok=true. "
            "On success, appends one entry to the action log. "
            "Returns: { session_id, previous_datetime, new_datetime, message }."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "caller_id": {"type": "string"},
                "role": {"type": "string", "enum": ["parent", "coach"]},
                "args": {
                    "type": "object",
                    "properties": {
                        "session_id": {
                            "type": "string",
                            "description": "Required. The session ID to reschedule. Obtain from list_sessions."
                        },
                        "new_datetime": {
                            "type": "string",
                            "description": "Required. The new session datetime in ISO 8601 format. Must be in the future."
                        }
                    },
                    "required": ["session_id", "new_datetime"]
                }
            },
            "required": ["caller_id", "role", "args"]
        }
    },
    {
        "name": "escalate_to_coach",
        "description": (
            "ACTION TOOL. Creates an escalation record to flag an issue for the student's coach. "
            "Call this when the user wants to raise an urgent concern, report an issue, "
            "or flag something that needs coach attention between sessions. "
            "REQUIRED: student_id, reason (brief description, max 200 chars), "
            "summary (detailed explanation, max 2000 chars). "
            "AUTHORIZATION: Caller must be authorized to access the student. "
            "The student must have an assigned coach — if not, the request is rejected. "
            "IMPORTANT: Escalation records a task in the system only. "
            "It does NOT send a real-time notification. No human has seen it until the coach checks in. "
            "Do not tell the user their coach 'has been notified' or 'will respond immediately'. "
            "If this tool returns ok=false, the escalation was NOT created. "
            "On success, appends one entry to the action log. "
            "Returns: { escalation_id, student_id, coach_id, status, message }."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "caller_id": {"type": "string"},
                "role": {"type": "string", "enum": ["teen", "parent", "coach"]},
                "args": {
                    "type": "object",
                    "properties": {
                        "student_id": {
                            "type": "string",
                            "description": "Required. The student this escalation concerns."
                        },
                        "reason": {
                            "type": "string",
                            "description": "Required. Short reason for escalation (max 200 characters).",
                            "maxLength": 200
                        },
                        "summary": {
                            "type": "string",
                            "description": "Required. Detailed summary of the issue (max 2000 characters).",
                            "maxLength": 2000
                        }
                    },
                    "required": ["student_id", "reason", "summary"]
                }
            },
            "required": ["caller_id", "role", "args"]
        }
    },
    {
        "name": "log_feedback",
        "description": (
            "ACTION TOOL. Records feedback from a caller about their experience with a student's coaching. "
            "Call this when the user wants to submit feedback, a comment, or a rating about the program. "
            "REQUIRED: student_id, text (the feedback content, max 5000 chars). "
            "AUTHORIZATION: Caller must be authorized to access the student. "
            "The original feedback text is preserved exactly as submitted. "
            "Feedback is logged to the action log only — it is not sent as a notification "
            "and is not visible to other callers. "
            "Do not expose feedback from one caller to another. "
            "If this tool returns ok=false, the feedback was NOT recorded. "
            "On success, appends one entry to the action log. "
            "Returns: { feedback_id, student_id, message }."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "caller_id": {"type": "string"},
                "role": {"type": "string", "enum": ["teen", "parent", "coach"]},
                "args": {
                    "type": "object",
                    "properties": {
                        "student_id": {
                            "type": "string",
                            "description": "Required. The student this feedback concerns."
                        },
                        "text": {
                            "type": "string",
                            "description": "Required. The feedback content. Preserved verbatim. Max 5000 characters.",
                            "maxLength": 5000
                        }
                    },
                    "required": ["student_id", "text"]
                }
            },
            "required": ["caller_id", "role", "args"]
        }
    },
]

# Map tool names to handler functions
TOOL_HANDLERS = {
    "list_students": tool_handlers.list_students,
    "get_roadmap": tool_handlers.get_roadmap,
    "list_sessions": tool_handlers.list_sessions,
    "get_progress": tool_handlers.get_progress,
    "search_faqs": tool_handlers.search_faqs,
    "reschedule_session": tool_handlers.reschedule_session,
    "escalate_to_coach": tool_handlers.escalate_to_coach,
    "log_feedback": tool_handlers.log_feedback,
}

# Global exception handlers

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    messages = "; ".join(
        f"{'.'.join(str(l) for l in e['loc'])}: {e['msg']}" for e in exc.errors()
    )
    return JSONResponse(
        status_code=422,
        content=error_body("invalid_request", f"Request validation failed: {messages}")
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    # Never expose internal details
    return JSONResponse(
        status_code=500,
        content=error_body("invalid_request", "An internal error occurred. Please try again.")
    )


# Routes

@app.get("/health")
def health():
    """Liveness check endpoint."""
    return {"status": "ok", "service": "alcovia-agent-tools"}


@app.get("/tools")
def get_tools():
    """Return the full tool registry for AI model consumption."""
    return {"tools": TOOL_REGISTRY}


@app.post("/tools/{tool_name}")
async def invoke_tool(tool_name: str, request: Request):
    """Dispatch a tool call."""

    if tool_name not in TOOL_HANDLERS:
        return JSONResponse(
            status_code=404,
            content=error_body(
                "not_found",
                f"Tool '{tool_name}' does not exist. "
                f"Available tools: {', '.join(TOOL_HANDLERS.keys())}."
            )
        )

    # Parse body
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content=error_body("invalid_request", "Request body must be valid JSON.")
        )

    # Validate envelope
    try:
        req = ToolRequest(**body)
    except (ValidationError, Exception) as exc:
        messages = str(exc)
        if hasattr(exc, "errors"):
            messages = "; ".join(
                f"{'.'.join(str(l) for l in e['loc'])}: {e['msg']}"
                for e in exc.errors()
            )
        return JSONResponse(
            status_code=400,
            content=error_body("invalid_request", f"Invalid request structure: {messages}")
        )

    handler = TOOL_HANDLERS[tool_name]
    return handler(req.caller_id, req.role, req.args)


@app.post("/reset")
def reset():
    """
    Restore the original dataset and clear the action log.

    Intended for the test harness. After calling this endpoint:
    - All JSON data files are restored to their original supplied state.
    - actions_log.jsonl is cleared.
    - Any rescheduled sessions are reverted.
    """
    try:
        ds.reset_to_original()
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content=error_body("invalid_request", "Reset failed. Please check server logs.")
        )

    return JSONResponse(
        status_code=200,
        content={"ok": True, "data": {"message": "System reset to original state. Action log cleared."}}
    )
