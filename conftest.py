"""
Shared fixtures for the test suite.

IMPORTANT: Every test that mutates data (reschedule, feedback, escalation)
must call /reset before OR be wrapped so that mutations do not bleed into
other tests. The `reset_state` fixture does this automatically.
"""

import json
import pytest
from fastapi.testclient import TestClient
from app.main import app

# ---------------------------------------------------------------------------
# Test client
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def client():
    """A single TestClient shared across the whole test session."""
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=False)
def reset_state(client):
    """
    Reset application state before each test that requests this fixture.
    Call like: def test_foo(client, reset_state): ...
    """
    client.post("/reset")
    yield
    client.post("/reset")


# ---------------------------------------------------------------------------
# Convenience request helpers
# ---------------------------------------------------------------------------

def tool_post(client, tool_name: str, caller_id: str, role: str, args: dict = None):
    """Helper to call POST /tools/{tool_name}."""
    if args is None:
        args = {}
    return client.post(
        f"/tools/{tool_name}",
        json={"caller_id": caller_id, "role": role, "args": args}
    )


# ---------------------------------------------------------------------------
# Known data constants (derived from the supplied data files)
# ---------------------------------------------------------------------------

# Students
ST_ALICE = "ST001"       # coach C001, parent P001
ST_BOB = "ST002"         # coach C001, parent P002
ST_CAROL = "ST003"       # coach C002, parent P003
ST_DAVID = "ST004"       # coach C002, parent P004
ST_EMMA = "ST005"        # coach C003, parents P005 P006
ST_FRANK = "ST006"       # coach C003, parent P007
ST_GRACE = "ST007"       # coach C001, parent P008
ST_HENRY = "ST008"       # coach C002, parent P009
ST_IRIS = "ST009"        # coach C003, parent P010
ST_JACK = "ST010"        # NO coach, parent P001

# Parents
P_SANDRA = "P001"        # children: ST001, ST010
P_CARLOS = "P002"        # children: ST002
P_PATRICIA = "P003"      # children: ST003
P_KEVIN = "P004"         # children: ST004
P_JANET = "P005"         # children: ST005
P_MICHAEL = "P006"       # children: ST005
P_REBECCA = "P007"       # children: ST006

# Coaches
C_SARAH = "C001"         # students: ST001, ST002, ST007
C_JAMES = "C002"         # students: ST003, ST004, ST008
C_PRIYA = "C003"         # students: ST005, ST006, ST009

# Sessions (upcoming relative to 2026-12-18T10:00:00Z)
SES_ALICE_UPCOMING_1 = "SES001"   # 2026-12-20T14:00:00Z
SES_ALICE_PAST_1 = "SES002"       # 2026-11-15T14:00:00Z
SES_ALICE_UPCOMING_2 = "SES003"   # 2027-01-10T14:00:00Z
SES_ALICE_PAST_2 = "SES020"       # 2026-10-01T14:00:00Z
SES_BOB_UPCOMING = "SES004"       # 2026-12-19T10:00:00Z
SES_DAVID_BORDERLINE = "SES008"   # 2026-12-18T09:00:00Z  (before ref time = past)
