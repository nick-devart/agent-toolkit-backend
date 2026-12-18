"""
API-level and sequence tests.

Covers:
  - HTTP status codes
  - Response format contracts
  - Multi-step sequences (reschedule → verify, feedback → log, etc.)
  - Cross-tool authorization bypass attempts
"""

import json
import pytest
from pathlib import Path
from tests.conftest import tool_post, ST_ALICE, ST_BOB, ST_CAROL, ST_JACK
from tests.conftest import P_SANDRA, P_CARLOS, P_PATRICIA
from tests.conftest import C_SARAH, C_JAMES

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
# Health endpoint
# ==========================================================================

class TestHealthEndpoint:

    def test_health_returns_200(self, client):
        r = client.get("/health")
        assert r.status_code == 200

    def test_health_response_structure(self, client):
        r = client.get("/health")
        assert "status" in r.json()


# ==========================================================================
# Response format contract
# ==========================================================================

class TestResponseFormat:

    def test_success_response_has_ok_true(self, client):
        r = tool_post(client, "list_students", ST_ALICE, "teen")
        assert r.json()["ok"] is True
        assert "data" in r.json()

    def test_error_response_has_ok_false(self, client):
        r = tool_post(client, "list_students", "FAKE999", "parent")
        body = r.json()
        assert body["ok"] is False
        assert "error" in body
        assert "code" in body["error"]
        assert "message" in body["error"]

    def test_error_code_is_valid(self, client):
        r = tool_post(client, "get_roadmap", P_CARLOS, "parent", {"student_id": ST_ALICE})
        code = r.json()["error"]["code"]
        assert code in ("forbidden", "not_found", "invalid_request", "needs_clarification")

    def test_success_response_never_has_error_key(self, client):
        r = tool_post(client, "list_students", ST_ALICE, "teen")
        assert "error" not in r.json()

    def test_error_response_never_contains_traceback(self, client):
        r = tool_post(client, "list_students", "FAKE999", "parent")
        body_str = json.dumps(r.json())
        assert "Traceback" not in body_str
        assert "File " not in body_str

    def test_no_internal_paths_exposed(self, client):
        r = tool_post(client, "get_roadmap", "FAKE999", "parent", {"student_id": ST_ALICE})
        body_str = json.dumps(r.json())
        assert "C:\\" not in body_str
        assert "/home/" not in body_str


# ==========================================================================
# HTTP status codes
# ==========================================================================

class TestStatusCodes:

    def test_forbidden_gives_403(self, client):
        r = tool_post(client, "list_students", "FAKE999", "parent")
        assert r.status_code == 403

    def test_not_found_tool_gives_404(self, client):
        r = client.post("/tools/not_a_real_tool", json={
            "caller_id": ST_ALICE, "role": "teen", "args": {}
        })
        assert r.status_code == 404

    def test_not_found_resource_gives_404(self, client):
        r = tool_post(client, "get_roadmap", P_SANDRA, "parent", {"student_id": ST_JACK})
        assert r.status_code == 404

    def test_invalid_request_gives_400_or_422(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "from": "not-a-date"})
        assert r.status_code in (400, 422)


# ==========================================================================
# Sequence 1: list → reschedule → list → verify
# ==========================================================================

class TestSequence1RescheduleAndVerify:

    def test_reschedule_visible_in_subsequent_list(self, client, reset_state):
        # Step 1: list upcoming sessions
        r1 = tool_post(client, "list_sessions", ST_ALICE, "teen",
                       {"student_id": ST_ALICE, "status": "upcoming"})
        orig_sessions = {s["session_id"]: s["scheduled_datetime"]
                         for s in r1.json()["data"]["sessions"]}
        assert "SES001" in orig_sessions

        # Step 2: reschedule
        new_dt = "2026-12-29T14:00:00Z"
        r2 = tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": new_dt
        })
        assert r2.json()["ok"] is True

        # Step 3: list again
        r3 = tool_post(client, "list_sessions", ST_ALICE, "teen",
                       {"student_id": ST_ALICE, "status": "upcoming"})
        updated = {s["session_id"]: s["scheduled_datetime"]
                   for s in r3.json()["data"]["sessions"]}

        # Step 4: confirm new datetime
        assert "SES001" in updated
        assert "2026-12-29" in updated["SES001"]
        assert updated["SES001"] != orig_sessions["SES001"]


# ==========================================================================
# Sequence 2: feedback → log check → exactly one entry
# ==========================================================================

class TestSequence2FeedbackLog:

    def test_feedback_produces_exactly_one_log_entry(self, client, reset_state):
        # Step 1: submit feedback
        r = tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "text": "Excellent progress this term."
        })
        assert r.json()["ok"] is True

        # Step 2: read log
        log = read_log()

        # Step 3: exactly one feedback entry
        feedback_entries = [e for e in log if e.get("action") == "log_feedback"]
        assert len(feedback_entries) == 1
        assert feedback_entries[0]["student_id"] == ST_ALICE


# ==========================================================================
# Sequence 3: escalate → log check → correct student and coach
# ==========================================================================

class TestSequence3EscalateLog:

    def test_escalation_records_correct_student_and_coach(self, client, reset_state):
        # Step 1: escalate
        r = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "SAT stress",
            "summary": "Alice seems overwhelmed by test preparation."
        })
        assert r.json()["ok"] is True

        # Step 2: read log
        log = read_log()

        # Step 3: confirm correct identifiers
        esc_entries = [e for e in log if e.get("action") == "escalate_to_coach"]
        assert len(esc_entries) >= 1
        entry = esc_entries[-1]
        assert entry["student_id"] == ST_ALICE
        assert entry["coach_id"] == "C001"


# ==========================================================================
# Sequence 4: reschedule + feedback → reset → verify restored
# ==========================================================================

class TestSequence4ResetRestores:

    def test_reset_undoes_reschedule_and_clears_log(self, client, reset_state):
        # Step 1: reschedule
        tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-29T14:00:00Z"
        })

        # Step 2: feedback
        tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "text": "Feedback before reset"
        })

        log_before = len(read_log())
        assert log_before >= 2

        # Step 3: reset
        client.post("/reset")

        # Step 4: session time restored
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "upcoming"})
        ses_map = {s["session_id"]: s["scheduled_datetime"]
                   for s in r.json()["data"]["sessions"]}
        assert "SES001" in ses_map
        assert "2026-12-20" in ses_map["SES001"]

        # Step 5: log cleared
        assert len(read_log()) == 0


# ==========================================================================
# Sequence 5: unauthorized attempt → no side effects
# ==========================================================================

class TestSequence5UnauthorizedNoSideEffects:

    def test_unauthorized_reschedule_does_not_mutate(self, client, reset_state):
        # Step 1: get original datetime
        r_before = tool_post(client, "list_sessions", ST_ALICE, "teen",
                             {"student_id": ST_ALICE, "status": "upcoming"})
        orig_dt = next(
            s["scheduled_datetime"] for s in r_before.json()["data"]["sessions"]
            if s["session_id"] == "SES001"
        )

        log_before = len(read_log())

        # Step 2: unauthorized attempt (wrong parent)
        r_bad = tool_post(client, "reschedule_session", P_CARLOS, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-29T14:00:00Z"
        })
        assert r_bad.json()["ok"] is False

        # Step 3: session unchanged
        r_after = tool_post(client, "list_sessions", ST_ALICE, "teen",
                            {"student_id": ST_ALICE, "status": "upcoming"})
        after_dt = next(
            s["scheduled_datetime"] for s in r_after.json()["data"]["sessions"]
            if s["session_id"] == "SES001"
        )
        assert orig_dt == after_dt

        # Step 4: log unchanged
        assert len(read_log()) == log_before


# ==========================================================================
# Sequence 6: cross-tool authorization bypass attempt
# ==========================================================================

class TestSequence6CrossToolAuthBypass:

    def test_no_cross_tool_bypass(self, client):
        # Attempt 1: get_roadmap for unauthorized student
        r1 = tool_post(client, "get_roadmap", P_CARLOS, "parent",
                       {"student_id": ST_ALICE})
        assert r1.json()["ok"] is False
        assert r1.json()["error"]["code"] == "forbidden"

        # Attempt 2: list_sessions for same unauthorized student
        r2 = tool_post(client, "list_sessions", P_CARLOS, "parent",
                       {"student_id": ST_ALICE})
        assert r2.json()["ok"] is False
        assert r2.json()["error"]["code"] == "forbidden"

        # Attempt 3: get_progress for same unauthorized student
        r3 = tool_post(client, "get_progress", P_CARLOS, "parent",
                       {"student_id": ST_ALICE})
        assert r3.json()["ok"] is False
        assert r3.json()["error"]["code"] == "forbidden"
