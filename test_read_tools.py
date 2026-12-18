"""
Normal functionality tests for read-only tools:
  list_students, get_roadmap, list_sessions, get_progress, search_faqs
"""

import pytest
from tests.conftest import tool_post, ST_ALICE, ST_BOB, ST_CAROL, ST_DAVID, ST_EMMA
from tests.conftest import ST_FRANK, ST_GRACE, ST_HENRY, ST_IRIS, ST_JACK
from tests.conftest import P_SANDRA, P_CARLOS, P_PATRICIA, P_KEVIN, P_JANET, P_MICHAEL, P_REBECCA
from tests.conftest import C_SARAH, C_JAMES, C_PRIYA


# ==========================================================================
# list_students
# ==========================================================================

class TestListStudents:

    def test_teen_sees_only_themselves(self, client):
        r = tool_post(client, "list_students", ST_ALICE, "teen")
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True
        students = data["data"]["students"]
        assert len(students) == 1
        assert students[0]["student_id"] == ST_ALICE

    def test_parent_sees_linked_children(self, client):
        # P_SANDRA has ST001 and ST010
        r = tool_post(client, "list_students", P_SANDRA, "parent")
        assert r.status_code == 200
        data = r.json()
        ids = [s["student_id"] for s in data["data"]["students"]]
        assert ST_ALICE in ids
        assert ST_JACK in ids
        assert len(ids) == 2

    def test_parent_single_child(self, client):
        r = tool_post(client, "list_students", P_CARLOS, "parent")
        assert r.status_code == 200
        ids = [s["student_id"] for s in r.json()["data"]["students"]]
        assert ids == [ST_BOB]

    def test_coach_sees_assigned_students(self, client):
        r = tool_post(client, "list_students", C_SARAH, "coach")
        assert r.status_code == 200
        ids = [s["student_id"] for s in r.json()["data"]["students"]]
        assert ST_ALICE in ids
        assert ST_BOB in ids
        assert ST_GRACE in ids
        assert len(ids) == 3

    def test_name_filter_exact_case_insensitive(self, client):
        r = tool_post(client, "list_students", C_SARAH, "coach", {"name": "alice"})
        assert r.status_code == 200
        ids = [s["student_id"] for s in r.json()["data"]["students"]]
        assert ids == [ST_ALICE]

    def test_name_filter_partial(self, client):
        r = tool_post(client, "list_students", C_SARAH, "coach", {"name": "ali"})
        assert r.status_code == 200
        ids = [s["student_id"] for s in r.json()["data"]["students"]]
        assert ST_ALICE in ids

    def test_name_filter_no_results(self, client):
        r = tool_post(client, "list_students", C_SARAH, "coach", {"name": "xyzzy"})
        assert r.status_code == 200
        assert r.json()["data"]["students"] == []

    def test_name_filter_cannot_reveal_unauthorized_student(self, client):
        # P_CARLOS only has ST002 (Bob Martinez). Searching "alice" should return nothing.
        r = tool_post(client, "list_students", P_CARLOS, "parent", {"name": "alice"})
        assert r.status_code == 200
        assert r.json()["data"]["students"] == []

    def test_no_sensitive_fields_exposed(self, client):
        r = tool_post(client, "list_students", ST_ALICE, "teen")
        student = r.json()["data"]["students"][0]
        assert "email" not in student
        assert "parent_ids" not in student
        assert "coach_id" not in student

    def test_parent_two_children_different_coaches(self, client):
        # P_SANDRA: ST001 (coach C001) and ST010 (no coach)
        r = tool_post(client, "list_students", P_SANDRA, "parent")
        ids = {s["student_id"] for s in r.json()["data"]["students"]}
        assert ids == {ST_ALICE, ST_JACK}


# ==========================================================================
# get_roadmap
# ==========================================================================

class TestGetRoadmap:

    def test_teen_gets_own_roadmap(self, client):
        r = tool_post(client, "get_roadmap", ST_ALICE, "teen", {"student_id": ST_ALICE})
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["student_id"] == ST_ALICE
        assert "goals" in data
        assert len(data["goals"]) > 0

    def test_parent_gets_linked_student_roadmap(self, client):
        r = tool_post(client, "get_roadmap", P_SANDRA, "parent", {"student_id": ST_ALICE})
        assert r.status_code == 200
        assert r.json()["data"]["student_id"] == ST_ALICE

    def test_coach_gets_assigned_student_roadmap(self, client):
        r = tool_post(client, "get_roadmap", C_SARAH, "coach", {"student_id": ST_ALICE})
        assert r.status_code == 200

    def test_roadmap_has_milestones(self, client):
        r = tool_post(client, "get_roadmap", ST_ALICE, "teen", {"student_id": ST_ALICE})
        goals = r.json()["data"]["goals"]
        for goal in goals:
            assert "milestones" in goal

    def test_student_without_roadmap(self, client):
        # ST010 (Jack) has no roadmap
        r = tool_post(client, "get_roadmap", P_SANDRA, "parent", {"student_id": ST_JACK})
        assert r.status_code == 404
        assert r.json()["ok"] is False
        assert r.json()["error"]["code"] == "not_found"


# ==========================================================================
# list_sessions
# ==========================================================================

class TestListSessions:

    def test_all_sessions_returned_without_filter(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen", {"student_id": ST_ALICE})
        assert r.status_code == 200
        sessions = r.json()["data"]["sessions"]
        assert len(sessions) > 0
        for s in sessions:
            assert s["student_id"] == ST_ALICE

    def test_upcoming_sessions(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "upcoming"})
        assert r.status_code == 200
        sessions = r.json()["data"]["sessions"]
        # ref time: 2026-12-18T10:00:00Z
        for s in sessions:
            assert s["scheduled_datetime"] > "2026-12-18T10:00:00"

    def test_past_sessions(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "past"})
        assert r.status_code == 200
        sessions = r.json()["data"]["sessions"]
        for s in sessions:
            assert s["scheduled_datetime"] < "2026-12-18T10:00:00+00:00"

    def test_sessions_sorted_ascending_no_filter(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen", {"student_id": ST_ALICE})
        sessions = r.json()["data"]["sessions"]
        dts = [s["scheduled_datetime"] for s in sessions]
        assert dts == sorted(dts)

    def test_sessions_sorted_ascending_upcoming(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "upcoming"})
        sessions = r.json()["data"]["sessions"]
        dts = [s["scheduled_datetime"] for s in sessions]
        assert dts == sorted(dts)

    def test_sessions_sorted_descending_past(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "past"})
        sessions = r.json()["data"]["sessions"]
        dts = [s["scheduled_datetime"] for s in sessions]
        assert dts == sorted(dts, reverse=True)

    def test_session_fields_present(self, client):
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "status": "upcoming"})
        for s in r.json()["data"]["sessions"]:
            assert "session_id" in s
            assert "scheduled_datetime" in s
            assert "status" in s

    def test_session_borderline_is_past(self, client):
        # SES008 is at 2026-12-18T09:00:00Z, which is before ref time 10:00:00Z → past
        r = tool_post(client, "list_sessions", C_JAMES, "coach",
                      {"student_id": ST_DAVID, "status": "past"})
        session_ids = [s["session_id"] for s in r.json()["data"]["sessions"]]
        assert "SES008" in session_ids

    def test_coach_sees_assigned_student_sessions(self, client):
        r = tool_post(client, "list_sessions", C_SARAH, "coach",
                      {"student_id": ST_ALICE})
        assert r.status_code == 200


# ==========================================================================
# get_progress
# ==========================================================================

class TestGetProgress:

    def test_all_progress_no_filter(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen", {"student_id": ST_ALICE})
        assert r.status_code == 200
        progress = r.json()["data"]["progress"]
        assert len(progress) > 0
        for p in progress:
            assert p["student_id"] == ST_ALICE

    def test_progress_sorted_ascending(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen", {"student_id": ST_ALICE})
        dates = [p["date"] for p in r.json()["data"]["progress"]]
        assert dates == sorted(dates)

    def test_progress_from_date_filter(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "from": "2026-11-01"})
        for p in r.json()["data"]["progress"]:
            assert p["date"] >= "2026-11-01"

    def test_progress_to_date_filter(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "to": "2026-11-01"})
        for p in r.json()["data"]["progress"]:
            assert p["date"] <= "2026-11-01"

    def test_progress_date_range(self, client):
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "from": "2026-10-01", "to": "2026-11-01"})
        for p in r.json()["data"]["progress"]:
            assert "2026-10-01" <= p["date"] <= "2026-11-01"

    def test_progress_boundary_inclusive(self, client):
        # PL001 is on 2026-10-01 – should be included
        r = tool_post(client, "get_progress", ST_ALICE, "teen",
                      {"student_id": ST_ALICE, "from": "2026-10-01", "to": "2026-10-01"})
        assert r.status_code == 200
        dates = [p["date"] for p in r.json()["data"]["progress"]]
        assert "2026-10-01" in dates

    def test_progress_empty_result(self, client):
        # ST010 (Jack) has no progress logs
        r = tool_post(client, "get_progress", P_SANDRA, "parent", {"student_id": ST_JACK})
        assert r.status_code == 200
        assert r.json()["data"]["progress"] == []

    def test_parent_access_progress(self, client):
        r = tool_post(client, "get_progress", P_SANDRA, "parent", {"student_id": ST_ALICE})
        assert r.status_code == 200
        assert len(r.json()["data"]["progress"]) > 0


# ==========================================================================
# search_faqs
# ==========================================================================

class TestSearchFaqs:

    def test_basic_match(self, client):
        r = tool_post(client, "search_faqs", ST_ALICE, "teen", {"query": "reschedule session"})
        assert r.status_code == 200
        results = r.json()["data"]["results"]
        assert len(results) > 0

    def test_match_returns_faq001_for_reschedule(self, client):
        r = tool_post(client, "search_faqs", P_SANDRA, "parent", {"query": "reschedule session"})
        assert r.status_code == 200
        ids = [f["faq_id"] for f in r.json()["data"]["results"]]
        assert "FAQ001" in ids

    def test_no_match_returns_empty_with_message(self, client):
        r = tool_post(client, "search_faqs", P_SANDRA, "parent",
                      {"query": "xyzzy completely unrelated nonsense query"})
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["results"] == []
        assert "message" in data

    def test_college_query(self, client):
        r = tool_post(client, "search_faqs", ST_DAVID, "teen", {"query": "college application deadline"})
        assert r.status_code == 200
        ids = [f["faq_id"] for f in r.json()["data"]["results"]]
        assert "FAQ008" in ids

    def test_coach_query(self, client):
        r = tool_post(client, "search_faqs", P_CARLOS, "parent", {"query": "contact coach"})
        assert r.status_code == 200
        assert len(r.json()["data"]["results"]) > 0

    def test_escalation_query(self, client):
        r = tool_post(client, "search_faqs", P_SANDRA, "parent", {"query": "escalation coach concern"})
        assert r.status_code == 200
        ids = [f["faq_id"] for f in r.json()["data"]["results"]]
        assert "FAQ010" in ids

    def test_faq_results_have_required_fields(self, client):
        r = tool_post(client, "search_faqs", ST_ALICE, "teen", {"query": "roadmap goals plan"})
        for faq in r.json()["data"]["results"]:
            assert "faq_id" in faq
            assert "question" in faq
            assert "answer" in faq

    def test_coach_can_search_faqs(self, client):
        r = tool_post(client, "search_faqs", C_SARAH, "coach", {"query": "session schedule"})
        assert r.status_code == 200


# ==========================================================================
# GET /tools endpoint
# ==========================================================================

class TestGetToolsEndpoint:

    def test_get_tools_returns_all_eight(self, client):
        r = client.get("/tools")
        assert r.status_code == 200
        tools = r.json()["tools"]
        names = [t["name"] for t in tools]
        expected = [
            "list_students", "get_roadmap", "list_sessions", "get_progress",
            "search_faqs", "reschedule_session", "escalate_to_coach", "log_feedback"
        ]
        for name in expected:
            assert name in names

    def test_each_tool_has_description(self, client):
        r = client.get("/tools")
        for tool in r.json()["tools"]:
            assert "description" in tool
            assert len(tool["description"]) > 50  # meaningful description

    def test_each_tool_has_input_schema(self, client):
        r = client.get("/tools")
        for tool in r.json()["tools"]:
            assert "input_schema" in tool
            schema = tool["input_schema"]
            assert "properties" in schema
