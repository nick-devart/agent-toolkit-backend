"""
Authorization and security tests.

Covers:
  - Parent cross-access
  - Teen cross-access
  - Coach cross-access
  - Invalid caller IDs
  - Role spoofing
  - Session ID belonging to another student
  - Privacy: existence not revealed before authorization
"""

import pytest
from tests.conftest import tool_post, ST_ALICE, ST_BOB, ST_CAROL, ST_DAVID, ST_JACK
from tests.conftest import P_SANDRA, P_CARLOS, P_PATRICIA, P_KEVIN
from tests.conftest import C_SARAH, C_JAMES, C_PRIYA


# ==========================================================================
# list_students authorization
# ==========================================================================

class TestListStudentsAuth:

    def test_invalid_caller_id_rejected(self, client):
        r = tool_post(client, "list_students", "NONEXISTENT999", "parent")
        assert r.status_code == 403
        assert r.json()["ok"] is False
        assert r.json()["error"]["code"] == "forbidden"

    def test_invalid_role_rejected(self, client):
        r = client.post("/tools/list_students", json={
            "caller_id": ST_ALICE,
            "role": "admin",
            "args": {}
        })
        assert r.status_code in (400, 422)
        assert r.json()["ok"] is False

    def test_role_spoofing_student_as_parent(self, client):
        # ST_ALICE claiming to be a parent
        r = tool_post(client, "list_students", ST_ALICE, "parent")
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "forbidden"

    def test_role_spoofing_parent_as_coach(self, client):
        # P_SANDRA claiming to be a coach
        r = tool_post(client, "list_students", P_SANDRA, "coach")
        assert r.status_code == 403

    def test_role_spoofing_coach_as_parent(self, client):
        r = tool_post(client, "list_students", C_SARAH, "parent")
        assert r.status_code == 403

    def test_missing_caller_id(self, client):
        r = client.post("/tools/list_students", json={
            "role": "parent",
            "args": {}
        })
        assert r.status_code in (400, 422)
        assert r.json()["ok"] is False


# ==========================================================================
# get_roadmap authorization
# ==========================================================================

class TestGetRoadmapAuth:

    def test_parent_cannot_access_another_parents_child(self, client):
        # P_CARLOS has only ST002; ST001 belongs to P_SANDRA
        r = tool_post(client, "get_roadmap", P_CARLOS, "parent", {"student_id": ST_ALICE})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "forbidden"

    def test_teen_cannot_access_another_students_roadmap(self, client):
        r = tool_post(client, "get_roadmap", ST_ALICE, "teen", {"student_id": ST_BOB})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "forbidden"

    def test_coach_cannot_access_unassigned_student(self, client):
        # C_SARAH has ST001, ST002, ST007 — not ST003
        r = tool_post(client, "get_roadmap", C_SARAH, "coach", {"student_id": ST_CAROL})
        assert r.status_code == 403

    def test_forbidden_does_not_reveal_existence(self, client):
        # An unauthorized parent asking for a student should get forbidden, not not_found
        r = tool_post(client, "get_roadmap", P_CARLOS, "parent", {"student_id": ST_ALICE})
        assert r.status_code == 403
        # Should NOT say "student not found" — that leaks info
        assert "not_found" not in r.json()["error"]["code"]

    def test_nonexistent_student_id_gives_forbidden(self, client):
        # An unauthorized caller asking for a nonexistent student
        r = tool_post(client, "get_roadmap", P_CARLOS, "parent", {"student_id": "ST999"})
        assert r.status_code == 403


# ==========================================================================
# list_sessions authorization
# ==========================================================================

class TestListSessionsAuth:

    def test_parent_cannot_access_unrelated_student_sessions(self, client):
        r = tool_post(client, "list_sessions", P_CARLOS, "parent",
                      {"student_id": ST_ALICE})
        assert r.status_code == 403

    def test_teen_cannot_access_another_student_sessions(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_BOB})
        assert r.status_code == 403

    def test_coach_cannot_access_unassigned_student_sessions(self, client):
        # C_SARAH cannot access ST_CAROL (assigned to C_JAMES)
        r = tool_post(client, "list_sessions", C_SARAH, "coach",
                      {"student_id": ST_CAROL})
        assert r.status_code == 403


# ==========================================================================
# get_progress authorization
# ==========================================================================

class TestGetProgressAuth:

    def test_parent_cannot_access_unrelated_progress(self, client):
        r = tool_post(client, "get_progress", P_CARLOS, "parent",
                      {"student_id": ST_ALICE})
        assert r.status_code == 403

    def test_teen_cannot_access_another_students_progress(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_BOB})
        assert r.status_code == 403

    def test_coach_cannot_access_unassigned_progress(self, client):
        r = tool_post(client, "get_progress", C_SARAH, "coach",
                      {"student_id": ST_CAROL})
        assert r.status_code == 403


# ==========================================================================
# search_faqs – no student-level auth, but caller must be valid
# ==========================================================================

class TestSearchFaqsAuth:

    def test_invalid_caller_cannot_search_faqs(self, client):
        r = tool_post(client, "search_faqs", "FAKE999", "parent", {"query": "session"})
        assert r.status_code == 403


# ==========================================================================
# reschedule_session authorization
# ==========================================================================

class TestRescheduleAuth:

    def test_teen_cannot_reschedule(self, client):
        r = tool_post(client, "reschedule_session", ST_ALICE, "teen", {
            "session_id": "SES001",
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "forbidden"

    def test_parent_cannot_reschedule_unrelated_student_session(self, client):
        # P_CARLOS's student is ST002, not ST001
        r = tool_post(client, "reschedule_session", P_CARLOS, "parent", {
            "session_id": "SES001",   # belongs to ST001
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        assert r.status_code == 403

    def test_coach_cannot_reschedule_unassigned_student_session(self, client):
        # C_SARAH cannot access ST003's sessions
        r = tool_post(client, "reschedule_session", C_SARAH, "coach", {
            "session_id": "SES006",   # belongs to ST003
            "new_datetime": "2026-12-27T15:00:00Z"
        })
        assert r.status_code == 403

    def test_session_id_from_different_student_forbidden(self, client):
        # P_CARLOS has ST002; SES001 belongs to ST001
        r = tool_post(client, "reschedule_session", P_CARLOS, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-27T14:00:00Z"
        })
        assert r.status_code == 403


# ==========================================================================
# escalate_to_coach authorization
# ==========================================================================

class TestEscalateAuth:

    def test_parent_cannot_escalate_unrelated_student(self, client):
        r = tool_post(client, "escalate_to_coach", P_CARLOS, "parent", {
            "student_id": ST_ALICE,
            "reason": "Test",
            "summary": "Unauthorized attempt"
        })
        assert r.status_code == 403

    def test_teen_cannot_escalate_another_student(self, client):
        r = tool_post(client, "escalate_to_coach", ST_ALICE, "teen", {
            "student_id": ST_BOB,
            "reason": "Test",
            "summary": "Unauthorized attempt"
        })
        assert r.status_code == 403

    def test_invalid_caller_cannot_escalate(self, client):
        r = tool_post(client, "escalate_to_coach", "FAKE999", "parent", {
            "student_id": ST_ALICE,
            "reason": "Test",
            "summary": "Fake caller"
        })
        assert r.status_code == 403


# ==========================================================================
# log_feedback authorization
# ==========================================================================

class TestLogFeedbackAuth:

    def test_parent_cannot_log_feedback_for_unrelated_student(self, client):
        r = tool_post(client, "log_feedback", P_CARLOS, "parent", {
            "student_id": ST_ALICE,
            "text": "Great progress!"
        })
        assert r.status_code == 403

    def test_teen_cannot_log_feedback_for_another_student(self, client):
        r = tool_post(client, "log_feedback", ST_ALICE, "teen", {
            "student_id": ST_BOB,
            "text": "Unauthorized feedback"
        })
        assert r.status_code == 403

    def test_invalid_caller_cannot_log_feedback(self, client):
        r = tool_post(client, "log_feedback", "FAKE999", "coach", {
            "student_id": ST_ALICE,
            "text": "Unauthorized"
        })
        assert r.status_code == 403
