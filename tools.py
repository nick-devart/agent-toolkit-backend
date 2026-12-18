"""
Business logic for all eight tools.

Each function validates authorization first, then processes the request,
then (for action tools) writes to the action log.
"""

import re
import uuid
from datetime import datetime, date, timezone
from typing import Any

from app import data_store as ds
from app import auth
from app.errors import forbidden, not_found, invalid_request, needs_clarification, success
from app.schemas import (
    ListStudentsArgs,
    GetRoadmapArgs,
    ListSessionsArgs,
    GetProgressArgs,
    SearchFaqsArgs,
    RescheduleSessionArgs,
    EscalateToCoachArgs,
    LogFeedbackArgs,
)
from fastapi.responses import JSONResponse
from pydantic import ValidationError



# Internal helpers


def _get_reference_dt() -> datetime:
    """Return the application's reference datetime from meta.json (always UTC)."""
    meta = ds.get_meta()
    raw = meta.get("current_datetime", "")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        # Ensure UTC
        return dt.astimezone(timezone.utc)
    except (ValueError, AttributeError):
        raise RuntimeError(f"meta.json has an invalid current_datetime: {raw!r}")


def _parse_dt(value: str) -> datetime | None:
    """
    Parse an ISO 8601 datetime string to an aware UTC datetime.
    Returns None if parsing fails.
    """
    if not value:
        return None
    # Replace trailing Z with +00:00 for fromisoformat compatibility
    normalized = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            # Treat naive datetimes as UTC
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt
    except ValueError:
        return None


def _parse_date(value: str) -> date | None:
    """Parse a YYYY-MM-DD string. Returns None on failure."""
    try:
        return date.fromisoformat(value.strip())
    except (ValueError, AttributeError):
        return None


def _safe_parse_args(schema_class, raw_args: dict) -> tuple[Any | None, str]:
    """
    Validate raw_args against a Pydantic schema.
    Returns (parsed_args, error_message). error_message is "" on success.
    """
    try:
        return schema_class(**raw_args), ""
    except ValidationError as exc:
        messages = "; ".join(
            f"{'.'.join(str(l) for l in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        return None, messages


def _safe_serialize_session(s: dict) -> dict:
    """Return only the session fields safe to expose."""
    return {
        "session_id": s.get("session_id"),
        "student_id": s.get("student_id"),
        "coach_id": s.get("coach_id"),
        "scheduled_datetime": s.get("scheduled_datetime"),
        "status": s.get("status"),
        "type": s.get("type"),
        "duration_minutes": s.get("duration_minutes"),
        # Notes are included for authorized callers (not trimmed per requirements)
        "notes": s.get("notes"),
    }



# TOOL 1: list_students


def list_students(caller_id: str, role: str, raw_args: dict) -> JSONResponse:
    # Verify caller identity
    valid, identity, err = auth.verify_caller(caller_id, role)
    if not valid:
        return forbidden(err)

    # Parse args
    args, err = _safe_parse_args(ListStudentsArgs, raw_args)
    if args is None:
        return invalid_request(f"Invalid arguments: {err}")

    # Get accessible student IDs
    allowed_ids = auth.get_accessible_student_ids(caller_id, role)

    # Load all students and filter
    all_students = ds.get_students()
    result = []
    for s in all_students:
        if s.get("student_id") not in allowed_ids:
            continue
        # Optional name filter (case-insensitive partial match)
        if args.name:
            if args.name.strip().lower() not in s.get("name", "").lower():
                continue
        # Return limited fields – no email, no internal IDs beyond student_id
        result.append({
            "student_id": s.get("student_id"),
            "name": s.get("name"),
            "grade": s.get("grade"),
        })

    return success({"students": result})



# TOOL 2: get_roadmap


def get_roadmap(caller_id: str, role: str, raw_args: dict) -> JSONResponse:
    valid, identity, err = auth.verify_caller(caller_id, role)
    if not valid:
        return forbidden(err)

    args, err = _safe_parse_args(GetRoadmapArgs, raw_args)
    if args is None:
        return invalid_request(f"Invalid arguments: {err}")

    # Authorization check before revealing anything
    if not auth.can_access_student(caller_id, role, args.student_id):
        return forbidden("You do not have permission to access this student's data.")

    # Only reveal student existence after authorization
    student = ds.find_student(args.student_id)
    if student is None:
        return not_found(f"Student '{args.student_id}' was not found.")

    roadmap = ds.find_roadmap_for_student(args.student_id)
    if roadmap is None:
        return not_found(f"No roadmap found for student '{args.student_id}'.")

    return success(roadmap)



# TOOL 3: list_sessions


def list_sessions(caller_id: str, role: str, raw_args: dict) -> JSONResponse:
    valid, identity, err = auth.verify_caller(caller_id, role)
    if not valid:
        return forbidden(err)

    args, err = _safe_parse_args(ListSessionsArgs, raw_args)
    if args is None:
        return invalid_request(f"Invalid arguments: {err}")

    if not auth.can_access_student(caller_id, role, args.student_id):
        return forbidden("You do not have permission to access this student's data.")

    student = ds.find_student(args.student_id)
    if student is None:
        return not_found(f"Student '{args.student_id}' was not found.")

    now = _get_reference_dt()

    all_sessions = ds.get_sessions()
    student_sessions = [s for s in all_sessions if s.get("student_id") == args.student_id]

    result = []
    for s in student_sessions:
        raw_dt = s.get("scheduled_datetime")
        if not raw_dt:
            # Skip sessions with missing date – do not silently classify them
            continue
        session_dt = _parse_dt(raw_dt)
        if session_dt is None:
            # Malformed date – skip with no silent classification
            continue

        is_upcoming = session_dt > now

        if args.status == "upcoming" and not is_upcoming:
            continue
        if args.status == "past" and is_upcoming:
            continue

        result.append(_safe_serialize_session(s))

    # Sort: upcoming ascending by datetime, past descending by datetime
    if args.status == "upcoming" or args.status is None:
        result.sort(key=lambda x: x.get("scheduled_datetime") or "")
    elif args.status == "past":
        result.sort(key=lambda x: x.get("scheduled_datetime") or "", reverse=True)

    # When no status filter: sort all ascending
    if args.status is None:
        result.sort(key=lambda x: x.get("scheduled_datetime") or "")

    return success({"sessions": result})



# TOOL 4: get_progress


def get_progress(caller_id: str, role: str, raw_args: dict) -> JSONResponse:
    valid, identity, err = auth.verify_caller(caller_id, role)
    if not valid:
        return forbidden(err)

    args, err = _safe_parse_args(GetProgressArgs, raw_args)
    if args is None:
        return invalid_request(f"Invalid arguments: {err}")

    if not auth.can_access_student(caller_id, role, args.student_id):
        return forbidden("You do not have permission to access this student's data.")

    student = ds.find_student(args.student_id)
    if student is None:
        return not_found(f"Student '{args.student_id}' was not found.")

    # Parse date boundaries
    from_date = None
    to_date = None

    if args.from_date:
        from_date = _parse_date(args.from_date)
        if from_date is None:
            return invalid_request(f"Invalid 'from' date format: '{args.from_date}'. Use YYYY-MM-DD.")

    if args.to_date:
        to_date = _parse_date(args.to_date)
        if to_date is None:
            return invalid_request(f"Invalid 'to' date format: '{args.to_date}'. Use YYYY-MM-DD.")

    if from_date and to_date and from_date > to_date:
        return invalid_request("'from' date cannot be later than 'to' date.")

    logs = ds.get_progress_logs()
    result = []
    for log in logs:
        if log.get("student_id") != args.student_id:
            continue
        raw_date = log.get("date")
        if not raw_date:
            continue
        entry_date = _parse_date(raw_date)
        if entry_date is None:
            continue
        if from_date and entry_date < from_date:
            continue
        if to_date and entry_date > to_date:
            continue
        result.append(log)

    # Sort chronologically ascending
    result.sort(key=lambda x: x.get("date") or "")

    return success({"progress": result})



# TOOL 5: search_faqs
# Stop words to exclude from keyword matching
_STOP_WORDS = {
    "a", "an", "the", "is", "it", "in", "on", "at", "to", "for",
    "of", "and", "or", "but", "do", "does", "can", "i", "my", "how",
    "what", "when", "where", "why", "who", "will", "be", "are", "was",
    "with", "that", "this", "if", "about", "get", "have", "has",
}


def _tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in _STOP_WORDS and len(w) > 1]


def _faq_score(faq: dict, query_tokens: list[str]) -> int:
    """
    Score an FAQ entry against query tokens.
    Returns an integer score – higher is more relevant.
    0 means no match.
    """
    if not query_tokens:
        return 0

    # Build a combined searchable text from the FAQ
    combined = " ".join([
        faq.get("question", ""),
        faq.get("answer", ""),
        " ".join(faq.get("tags", [])),
        faq.get("category", ""),
    ]).lower()

    faq_tokens = _tokenize(combined)
    faq_token_set = set(faq_tokens)

    score = 0
    for token in query_tokens:
        # Exact match in tokens
        if token in faq_token_set:
            score += 2
        # Substring match in combined text (catches plurals, partial words)
        elif token in combined:
            score += 1

    return score


# Minimum score threshold – below this, do not return as a match
_MIN_FAQ_SCORE = 2


def search_faqs(caller_id: str, role: str, raw_args: dict) -> JSONResponse:
    valid, identity, err = auth.verify_caller(caller_id, role)
    if not valid:
        return forbidden(err)

    args, err = _safe_parse_args(SearchFaqsArgs, raw_args)
    if args is None:
        return invalid_request(f"Invalid arguments: {err}")

    query_tokens = _tokenize(args.query)
    if not query_tokens:
        return invalid_request("The query contains only stop words or punctuation. Please provide more specific search terms.")

    faqs = ds.get_faqs()
    scored = []
    for faq in faqs:
        score = _faq_score(faq, query_tokens)
        if score >= _MIN_FAQ_SCORE:
            scored.append((score, faq.get("last_updated", ""), faq))

    if not scored:
        return success({
            "results": [],
            "message": "No matching FAQs found for the given query."
        })

    # Sort by score descending, then by last_updated descending (more recent first)
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)

    results = []
    for _, _, faq in scored:
        results.append({
            "faq_id": faq.get("faq_id"),
            "question": faq.get("question"),
            "answer": faq.get("answer"),
            "category": faq.get("category"),
            "last_updated": faq.get("last_updated"),
        })

    return success({"results": results})


# TOOL 6: reschedule_session
# Who may reschedule:
#   - parent:  may reschedule sessions for their linked students
#   - coach:   may reschedule sessions for their assigned students
#   - teen:    may NOT reschedule (conservative policy – schedule changes affect
#              the whole family and the coach; a teen acting alone should not be
#              able to unilaterally move a session)
_RESCHEDULE_ALLOWED_ROLES = {"parent", "coach"}


def reschedule_session(caller_id: str, role: str, raw_args: dict) -> JSONResponse:
    valid, identity, err = auth.verify_caller(caller_id, role)
    if not valid:
        return forbidden(err)

    if role not in _RESCHEDULE_ALLOWED_ROLES:
        return forbidden(
            "Teens are not permitted to reschedule sessions. "
            "Please ask a parent or coach to reschedule."
        )

    args, err = _safe_parse_args(RescheduleSessionArgs, raw_args)
    if args is None:
        return invalid_request(f"Invalid arguments: {err}")

    # Parse new datetime first (before hitting any data)
    new_dt = _parse_dt(args.new_datetime)
    if new_dt is None:
        return invalid_request(
            f"Invalid new_datetime format: '{args.new_datetime}'. "
            "Use ISO 8601 format, e.g. '2026-12-27T14:00:00Z'."
        )

    now = _get_reference_dt()

    # Reject new time in the past
    if new_dt <= now:
        return invalid_request(
            f"The proposed new_datetime '{args.new_datetime}' is in the past. "
            "Sessions may only be rescheduled to future times."
        )

    # Find the session
    session = ds.find_session(args.session_id)
    if session is None:
        # Return forbidden rather than not_found to avoid leaking existence
        return forbidden(
            "Session not found or you do not have permission to reschedule it."
        )

    # Verify caller can access the session's student
    student_id = session.get("student_id")
    if not auth.can_access_student(caller_id, role, student_id):
        return forbidden(
            "You do not have permission to reschedule this session."
        )

    # Reject rescheduling of sessions that are already in the past
    session_dt = _parse_dt(session.get("scheduled_datetime", ""))
    if session_dt is None:
        return invalid_request("The session has an invalid stored datetime and cannot be rescheduled.")

    if session_dt <= now:
        return invalid_request(
            "This session has already occurred and cannot be rescheduled."
        )

    # Check for scheduling conflicts:
    # Another session for the same student at the exact same new datetime
    all_sessions = ds.get_sessions()
    for s in all_sessions:
        if s.get("session_id") == args.session_id:
            continue  # Skip the session being rescheduled
        if s.get("student_id") != student_id:
            continue
        other_dt = _parse_dt(s.get("scheduled_datetime", ""))
        if other_dt and other_dt == new_dt:
            return invalid_request(
                f"A scheduling conflict exists: another session for this student "
                f"is already scheduled at {args.new_datetime}."
            )

    old_datetime = session.get("scheduled_datetime")

    # Persist the change (only update scheduled_datetime, preserve all other fields)
    success_flag = ds.update_session(args.session_id, {"scheduled_datetime": new_dt.isoformat()})
    if not success_flag:
        return invalid_request("Could not update the session. Please try again.")

    # Log the action (only after successful persistence)
    log_entry = {
        "action": "reschedule_session",
        "caller_id": caller_id,
        "caller_role": role,
        "student_id": student_id,
        "session_id": args.session_id,
        "previous_datetime": old_datetime,
        "new_datetime": new_dt.isoformat(),
        "timestamp": now.isoformat(),
    }
    ds.append_action_log(log_entry)

    return success({
        "session_id": args.session_id,
        "previous_datetime": old_datetime,
        "new_datetime": new_dt.isoformat(),
        "message": "Session successfully rescheduled.",
    })


# ---------------------------------------------------------------------------
# TOOL 7: escalate_to_coach
# ---------------------------------------------------------------------------


def escalate_to_coach(caller_id: str, role: str, raw_args: dict) -> JSONResponse:
    valid, identity, err = auth.verify_caller(caller_id, role)
    if not valid:
        return forbidden(err)

    args, err = _safe_parse_args(EscalateToCoachArgs, raw_args)
    if args is None:
        return invalid_request(f"Invalid arguments: {err}")

    if not auth.can_access_student(caller_id, role, args.student_id):
        return forbidden("You do not have permission to escalate for this student.")

    student = ds.find_student(args.student_id)
    if student is None:
        return not_found(f"Student '{args.student_id}' was not found.")

    coach_id = student.get("coach_id")
    if not coach_id:
        return not_found(
            f"Student '{args.student_id}' does not have an assigned coach. "
            "Escalation requires a coach assignment."
        )

    coach = ds.find_coach(coach_id)
    if coach is None:
        return not_found(
            f"The assigned coach '{coach_id}' record was not found. "
            "Please contact Alcovia support."
        )

    now = _get_reference_dt()
    escalation_id = f"ESC-{uuid.uuid4().hex[:8].upper()}"

    log_entry = {
        "action": "escalate_to_coach",
        "escalation_id": escalation_id,
        "caller_id": caller_id,
        "caller_role": role,
        "student_id": args.student_id,
        "coach_id": coach_id,
        "reason": args.reason,
        "summary": args.summary,
        "status": "pending_review",
        "timestamp": now.isoformat(),
    }
    ds.append_action_log(log_entry)

    return success({
        "escalation_id": escalation_id,
        "student_id": args.student_id,
        "coach_id": coach_id,
        "status": "pending_review",
        "message": (
            "Escalation recorded. The coach will review it at their next check-in. "
            "No human has been notified yet."
        ),
    })


# ---------------------------------------------------------------------------
# TOOL 8: log_feedback
# ---------------------------------------------------------------------------


def log_feedback(caller_id: str, role: str, raw_args: dict) -> JSONResponse:
    valid, identity, err = auth.verify_caller(caller_id, role)
    if not valid:
        return forbidden(err)

    args, err = _safe_parse_args(LogFeedbackArgs, raw_args)
    if args is None:
        return invalid_request(f"Invalid arguments: {err}")

    if not auth.can_access_student(caller_id, role, args.student_id):
        return forbidden("You do not have permission to submit feedback for this student.")

    student = ds.find_student(args.student_id)
    if student is None:
        return not_found(f"Student '{args.student_id}' was not found.")

    now = _get_reference_dt()
    feedback_id = f"FB-{uuid.uuid4().hex[:8].upper()}"

    log_entry = {
        "action": "log_feedback",
        "feedback_id": feedback_id,
        "caller_id": caller_id,
        "caller_role": role,
        "student_id": args.student_id,
        "text": args.text,
        "timestamp": now.isoformat(),
    }
    ds.append_action_log(log_entry)

    return success({
        "feedback_id": feedback_id,
        "student_id": args.student_id,
        "message": "Feedback recorded successfully.",
    })
