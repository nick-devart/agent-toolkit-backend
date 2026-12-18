"""
Input validation and data integrity edge case tests.
"""

import pytest
from tests.conftest import tool_post, ST_ALICE, ST_BOB, ST_JACK
from tests.conftest import P_SANDRA, P_CARLOS
from tests.conftest import C_SARAH


# ==========================================================================
# Input validation – general
# ==========================================================================

class TestInputValidation:

    def test_malformed_json_rejected(self, client):
        r = client.post(
            "/tools/list_students",
            content=b"not json at all {{{",
            headers={"Content-Type": "application/json"}
        )
        assert r.status_code in (400, 422)
        assert r.json()["ok"] is False

    def test_unknown_tool_returns_not_found(self, client):
        r = client.post("/tools/nonexistent_tool", json={
            "caller_id": ST_ALICE,
            "role": "teen",
            "args": {}
        })
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "not_found"

    def test_missing_caller_id_field(self, client):
        r = client.post("/tools/list_students", json={
            "role": "teen",
            "args": {}
        })
        assert r.status_code in (400, 422)
        assert r.json()["ok"] is False

    def test_missing_role_field(self, client):
        r = client.post("/tools/list_students", json={
            "caller_id": ST_ALICE,
            "args": {}
        })
        assert r.status_code in (400, 422)
        assert r.json()["ok"] is False

    def test_blank_caller_id(self, client):
        r = client.post("/tools/list_students", json={
            "caller_id": "   ",
            "role": "teen",
            "args": {}
        })
        assert r.status_code in (400, 422)
        assert r.json()["ok"] is False

    def test_invalid_role_value(self, client):
        r = client.post("/tools/list_students", json={
            "caller_id": ST_ALICE,
            "role": "superuser",
            "args": {}
        })
        assert r.status_code in (400, 422)

    def test_empty_args_accepted_where_all_optional(self, client):
        r = tool_post(client, "list_students", ST_ALICE, "teen", {})
        assert r.status_code == 200

    def test_extra_args_ignored_safely(self, client):
        r = tool_post(client, "list_students", ST_ALICE, "teen",
                      {"name": "alice", "injected_field": "value"})
        assert r.status_code == 200


# ==========================================================================
# Input validation – get_roadmap
# ==========================================================================

class TestGetRoadmapValidation:

    def test_missing_student_id(self, client):
        r = tool_post(client, "get_roadmap", ST_ALICE, "teen", {})
        assert r.status_code in (400, 422)
        assert r.json()["ok"] is False

    def test_empty_student_id(self, client):
        r = tool_post(client, "get_roadmap", ST_ALICE, "teen", {"student_id": ""})
        assert r.status_code in (400, 422)


# ==========================================================================
# Input validation – list_sessions
# ==========================================================================

class TestListSessionsValidation:

    def test_missing_student_id(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen", {})
        assert r.status_code in (400, 422)

    def test_invalid_status_value(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "future"})
        assert r.status_code in (400, 422)
        assert r.json()["ok"] is False

    def test_invalid_status_value_all(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "all"})
        assert r.status_code in (400, 422)


# ==========================================================================
# Input validation – get_progress
# ==========================================================================

class TestGetProgressValidation:

    def test_missing_student_id(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen", {})
        assert r.status_code in (400, 422)

    def test_invalid_from_date_format(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "from": "not-a-date"})
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_request"

    def test_invalid_to_date_format(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "to": "2026/11/01"})
        assert r.status_code == 400

    def test_reversed_date_range_rejected(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "from": "2026-12-01", "to": "2026-10-01"})
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_request"

    def test_same_from_to_accepted(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "from": "2026-10-01", "to": "2026-10-01"})
        assert r.status_code == 200


# ==========================================================================
# Input validation – search_faqs
# ==========================================================================

class TestSearchFaqsValidation:

    def test_missing_query(self, client):
        r = tool_post(client, "search_faqs", P_SANDRA, "parent", {})
        assert r.status_code in (400, 422)

    def test_empty_query(self, client):
        r = tool_post(client, "search_faqs", P_SANDRA, "parent", {"query": ""})
        assert r.status_code in (400, 422)

    def test_whitespace_only_query(self, client):
        r = tool_post(client, "search_faqs", P_SANDRA, "parent", {"query": "   "})
        assert r.status_code in (400, 422)

    def test_stopwords_only_query(self, client):
        r = tool_post(client, "search_faqs", P_SANDRA, "parent", {"query": "how is the a an"})
        assert r.status_code == 400

    def test_excessively_long_query(self, client):
        r = tool_post(client, "search_faqs", P_SANDRA, "parent",
                      {"query": "word " * 200})
        assert r.status_code in (400, 422)


# ==========================================================================
# Input validation – reschedule_session
# ==========================================================================

class TestRescheduleValidation:

    def test_missing_session_id(self, client):
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent",
                      {"new_datetime": "2026-12-27T14:00:00Z"})
        assert r.status_code in (400, 422)

    def test_missing_new_datetime(self, client):
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent",
                      {"session_id": "SES001"})
        assert r.status_code in (400, 422)

    def test_invalid_datetime_format(self, client):
        r = tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "not-a-datetime"
        })
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_request"


# ==========================================================================
# Input validation – escalate_to_coach
# ==========================================================================

class TestEscalateValidation:

    def test_missing_student_id(self, client):
        r = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "reason": "Issue",
            "summary": "Details"
        })
        assert r.status_code in (400, 422)

    def test_missing_reason(self, client):
        r = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "summary": "Details here"
        })
        assert r.status_code in (400, 422)

    def test_missing_summary(self, client):
        r = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "Issue"
        })
        assert r.status_code in (400, 422)

    def test_blank_reason_rejected(self, client):
        r = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "   ",
            "summary": "Some detail"
        })
        assert r.status_code in (400, 422)

    def test_excessively_long_reason(self, client):
        r = tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "x" * 300,
            "summary": "Details"
        })
        assert r.status_code in (400, 422)


# ==========================================================================
# Input validation – log_feedback
# ==========================================================================

class TestLogFeedbackValidation:

    def test_missing_student_id(self, client):
        r = tool_post(client, "log_feedback", P_SANDRA, "parent",
                      {"text": "Good session"})
        assert r.status_code in (400, 422)

    def test_missing_text(self, client):
        r = tool_post(client, "log_feedback", P_SANDRA, "parent",
                      {"student_id": ST_ALICE})
        assert r.status_code in (400, 422)

    def test_blank_text_rejected(self, client):
        r = tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "text": "   "
        })
        assert r.status_code in (400, 422)

    def test_excessively_long_text(self, client):
        r = tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "text": "x" * 6000
        })
        assert r.status_code in (400, 422)
