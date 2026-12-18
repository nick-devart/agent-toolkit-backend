"""
Tests for POST /reset endpoint.
"""

import json
import pytest
from pathlib import Path
from tests.conftest import tool_post, ST_ALICE, P_SANDRA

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


class TestReset:

    def test_reset_returns_ok(self, client):
        r = client.post("/reset")
        assert r.status_code == 200
        assert r.json()["ok"] is True

    def test_reset_clears_action_log(self, client):
        # Generate some log entries
        tool_post(client, "log_feedback", P_SANDRA, "parent", {
            "student_id": ST_ALICE, "text": "Some feedback"
        })
        assert len(read_log()) > 0

        client.post("/reset")
        assert len(read_log()) == 0

    def test_reset_restores_original_session_datetime(self, client):
        # Note the original datetime
        r_before = tool_post(client, "list_sessions", ST_ALICE, "teen",
                             {"student_id": ST_ALICE, "status": "upcoming"})
        orig_dt = next(
            s["scheduled_datetime"]
            for s in r_before.json()["data"]["sessions"]
            if s["session_id"] == "SES001"
        )

        # Reschedule it
        tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-29T14:00:00Z"
        })

        # Verify it changed
        r_changed = tool_post(client, "list_sessions", ST_ALICE, "teen",
                              {"student_id": ST_ALICE, "status": "upcoming"})
        changed_dts = [s["scheduled_datetime"] for s in r_changed.json()["data"]["sessions"]
                       if s["session_id"] == "SES001"]
        assert len(changed_dts) == 1
        assert "2026-12-29" in changed_dts[0]

        # Reset
        client.post("/reset")

        # Verify restored
        r_after = tool_post(client, "list_sessions", ST_ALICE, "teen",
                            {"student_id": ST_ALICE, "status": "upcoming"})
        restored_dts = [s["scheduled_datetime"] for s in r_after.json()["data"]["sessions"]
                        if s["session_id"] == "SES001"]
        assert len(restored_dts) == 1
        assert "2026-12-20" in restored_dts[0]

    def test_multiple_resets_are_idempotent(self, client):
        client.post("/reset")
        client.post("/reset")
        client.post("/reset")
        # Should still work
        r = client.get("/health")
        assert r.status_code == 200

    def test_reset_after_multiple_actions(self, client):
        # Perform several actions
        tool_post(client, "log_feedback", P_SANDRA, "parent",
                  {"student_id": ST_ALICE, "text": "Feedback 1"})
        tool_post(client, "log_feedback", P_SANDRA, "parent",
                  {"student_id": ST_ALICE, "text": "Feedback 2"})
        tool_post(client, "escalate_to_coach", P_SANDRA, "parent", {
            "student_id": ST_ALICE,
            "reason": "Test",
            "summary": "Details"
        })
        tool_post(client, "reschedule_session", P_SANDRA, "parent", {
            "session_id": "SES001",
            "new_datetime": "2026-12-27T14:00:00Z"
        })

        log_count = len(read_log())
        assert log_count >= 4

        client.post("/reset")

        assert len(read_log()) == 0

    def test_reset_does_not_affect_original_data_files(self, client):
        # Reset and verify original sessions file is intact
        client.post("/reset")
        r = tool_post(client, "list_sessions", ST_ALICE, "teen",
                      {"student_id": ST_ALICE})
        assert r.status_code == 200
        ids = [s["session_id"] for s in r.json()["data"]["sessions"]]
        assert "SES001" in ids
        assert "SES002" in ids
