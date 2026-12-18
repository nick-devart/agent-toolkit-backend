"""
Tests for action tools: reschedule_session, escalate_to_coach, log_feedback.
"""

import json
import pytest
from pathlib import Path
from tests.conftest import tool_post, ST_ALICE, ST_BOB, ST_JACK
from tests.conftest import P_SANDRA, P_CARLOS, P_JANET, P_MICHAEL
from tests.conftest import C_SARAH, C_JAMES, C_PRIYA

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ACTIONS_LOG = PROJECT_ROOT / "actions_log.jsonl"


def read_log():
    if not ACTIONS_LOG.exists():
        return []
    entries = []
    with open(ACTIONS_LOG, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


# ==========================================================================
# reschedule_session
# ==========================================================================

class TestRescheduleSession:

    def test_parent_can_reschedule_upcoming_session(self, client, reset_state):
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True
        assert data["data"]["session_id"] == "SES001"
        assert data["data"]["new_datetime"] == "2026-12-27T14:00:00+00:00"

    def test_coach_can_reschedule_assigned_student_session(self, client, reset_state):
        r = tool_post(client, "reschedule_session", C_SARAH, "coach", {
            "session_id": "SES001",
            "new_datetime": "2026-12-28T10:00:00Z"
        })
        assert r.status_code == 200
        assert r.json()["ok"] is True

    def test_reschedule_persists(self, client, reset_state):
        new_dt = "2026-12-29T14:00:00Z"
        tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": new_dt
        })
        # Verify via list_sessions
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "upcoming"})
        dts = [s["scheduled_datetime"] for s in r.json()["data"]["sessions"]]
        assert any("2026-12-29" in dt for dt in dts)

    def test_reschedule_logs_action(self, client, reset_state):
        log_before = len(read_log())
        tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        log_after = read_log()
        assert len(log_after) == log_before + 1
        assert log_after[-1]["action"] == "reschedule_session"

    def test_reschedule_logs_exact_one_entry(self, client, reset_state):
        log_before = len(read_log())
        tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        assert len(read_log()) == log_before + 1

    def test_cannot_reschedule_past_session(self, client, reset_state):
        # SES002 is 2026-11-15 → past
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES002",
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        assert r.status_code in (400, 403)
        assert r.json()["ok"] is False

    def test_cannot_reschedule_to_past_datetime(self, client, reset_state):
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-01T14:00:00Z"  # before ref time
        })
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_request"

    def test_scheduling_conflict_rejected(self, client, reset_state):
        # SES003 is 2027-01-10T14:00:00Z — also Alice's session
        # Try to reschedule SES001 to that exact time
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2027-01-10T14:00:00Z"
        })
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_request"

    def test_invalid_session_id_forbidden(self, client, reset_state):
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES999",
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        assert r.status_code == 403

    def test_failed_reschedule_does_not_log(self, client, reset_state):
        log_before = len(read_log())
        tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES002",  # past session
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        assert len(read_log()) == log_before

    def test_repeated_reschedule(self, client, reset_state):
        tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        # Reschedule again to a different time
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-28T14:00:00Z"
        })
        assert r.status_code == 200
        assert r.json()["ok"] is True


# ==========================================================================
# escalate_to_coach
# ==========================================================================

class TestEscalateToCoach:

    def test_parent_can_escalate(self, client, reset_state):
        r = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "Academic concern",
            "summary": "Alice seems overwhelmed by SAT prep."
        })
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["student_id"] == ST_ALICE
        assert data["coach_id"] == "C001"
        assert data["status"] == "pending_review"

    def test_teen_can_escalate_own_record(self, client, reset_state):
        r = tool_post(client, "escalate_to_coach", ST_ALICE, "teen", {
            "student_id": ST_ALICE,
            "reason": "Need help",
            "summary": "I am struggling with college essays."
        })
        assert r.status_code == 200

    def test_escalation_logs_action(self, client, reset_state):
        log_before = len(read_log())
        tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "Test reason",
            "summary": "Test summary detail here."
        })
        log_after = read_log()
        assert len(log_after) == log_before + 1
        entry = log_after[-1]
        assert entry["action"] == "escalate_to_coach"
        assert entry["student_id"] == ST_ALICE
        assert entry["coach_id"] == "C001"

    def test_escalation_without_assigned_coach(self, client, reset_state):
        # ST010 (Jack) has no coach
        r = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_JACK,
            "reason": "No coach issue",
            "summary": "Jack needs to be assigned a coach."
        })
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "not_found"

    def test_escalation_has_unique_id(self, client, reset_state):
        r1 = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "Issue 1",
            "summary": "First escalation."
        })
        r2 = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "Issue 2",
            "summary": "Second escalation."
        })
        id1 = r1.json()["data"]["escalation_id"]
        id2 = r2.json()["data"]["escalation_id"]
        assert id1 != id2

    def test_failed_escalation_does_not_log(self, client, reset_state):
        log_before = len(read_log())
        tool_post(client, "escalate_to_coach", P_CARLOS, "parent", {
            "student_id": ST_ALICE,
            "reason": "Unauthorized",
            "summary": "Should not be logged."
        })
        assert len(read_log()) == log_before


# ==========================================================================
# log_feedback
# ==========================================================================

class TestLogFeedback:

    def test_parent_can_log_feedback(self, client, reset_state):
        r = tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "text": "Very happy with Alice's progress this month."
        })
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["student_id"] == ST_ALICE
        assert "feedback_id" in data

    def test_teen_can_log_feedback_for_self(self, client, reset_state):
        r = tool_post(client, "log_feedback", ST_ALICE, "teen", {
            "student_id": ST_ALICE,
            "text": "I really enjoyed my last session."
        })
        assert r.status_code == 200

    def test_feedback_logs_action(self, client, reset_state):
        log_before = len(read_log())
        tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "text": "Great coaching sessions!"
        })
        log_after = read_log()
        assert len(log_after) == log_before + 1
        entry = log_after[-1]
        assert entry["action"] == "log_feedback"
        assert entry["student_id"] == ST_ALICE
        assert entry["text"] == "Great coaching sessions!"

    def test_feedback_text_preserved_verbatim(self, client, reset_state):
        original = "Session was very helpful! Really appreciate it. 👍"
        tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "text": original
        })
        log = read_log()
        assert log[-1]["text"] == original

    def test_feedback_has_unique_id(self, client, reset_state):
        r1 = tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE, "text": "First"
        })
        r2 = tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE, "text": "Second"
        })
        assert r1.json()["data"]["feedback_id"] != r2.json()["data"]["feedback_id"]

    def test_failed_feedback_does_not_log(self, client, reset_state):
        log_before = len(read_log())
        tool_post(client, "log_feedback", P_CARLOS, "parent", {
            "student_id": ST_ALICE,
            "text": "Unauthorized"
        })
        assert len(read_log()) == log_before
