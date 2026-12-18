"""
Centralized data access layer.

All reads and writes to JSON files go through this module.
Paths are resolved relative to the project root (the directory containing
this package), not the terminal's working directory.
"""

import json
import shutil
import threading
from pathlib import Path
from typing import Any

# Path resolution – always relative to the project root

# app/data_store.py  →  app/  →  project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
ORIGINAL_DIR = DATA_DIR / "original"
ACTIONS_LOG = PROJECT_ROOT / "actions_log.jsonl"

# File-level lock for concurrent modifications
_write_lock = threading.Lock()

# Generic helpers

def _load(filename: str) -> Any:
    path = DATA_DIR / filename
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _save(filename: str, data: Any) -> None:
    """Atomic-ish write: write to a .tmp file then replace."""
    path = DATA_DIR / filename
    tmp = path.with_suffix(".tmp")
    with _write_lock:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        tmp.replace(path)


# Dataset accessors (read-only)

def get_students() -> list[dict]:
    return _load("students.json")


def get_parents() -> list[dict]:
    return _load("parents.json")


def get_coaches() -> list[dict]:
    return _load("coaches.json")


def get_roadmaps() -> list[dict]:
    return _load("roadmaps.json")


def get_sessions() -> list[dict]:
    return _load("sessions.json")


def get_progress_logs() -> list[dict]:
    return _load("progress_logs.json")


def get_faqs() -> list[dict]:
    return _load("faqs.json")


def get_meta() -> dict:
    return _load("meta.json")


# Lookup helpers

def find_student(student_id: str) -> dict | None:
    for s in get_students():
        if s.get("student_id") == student_id:
            return s
    return None


def find_parent(parent_id: str) -> dict | None:
    for p in get_parents():
        if p.get("parent_id") == parent_id:
            return p
    return None


def find_coach(coach_id: str) -> dict | None:
    for c in get_coaches():
        if c.get("coach_id") == coach_id:
            return c
    return None


def find_session(session_id: str) -> dict | None:
    for s in get_sessions():
        if s.get("session_id") == session_id:
            return s
    return None


def find_roadmap_for_student(student_id: str) -> dict | None:
    for rm in get_roadmaps():
        if rm.get("student_id") == student_id:
            return rm
    return None


# Mutation helpers

def update_session(session_id: str, updated_fields: dict) -> bool:
    """Update specific fields on one session and persist."""
    sessions = get_sessions()
    for i, s in enumerate(sessions):
        if s.get("session_id") == session_id:
            sessions[i] = {**s, **updated_fields}
            _save("sessions.json", sessions)
            return True
    return False


# Action log

def append_action_log(entry: dict) -> None:
    """Append one JSON object as a new line in actions_log.jsonl."""
    line = json.dumps(entry, ensure_ascii=False)
    with _write_lock:
        with open(ACTIONS_LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def read_action_log() -> list[dict]:
    """Return all action log entries as a list."""
    if not ACTIONS_LOG.exists():
        return []
    entries = []
    with open(ACTIONS_LOG, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return entries


# Reset

def reset_to_original() -> None:
    """
    Copy every original JSON file back to the data directory and
    clear the action log.
    """
    files = [
        "students.json",
        "parents.json",
        "coaches.json",
        "roadmaps.json",
        "sessions.json",
        "progress_logs.json",
        "faqs.json",
        "meta.json",
        "sample_calls.json",
    ]
    with _write_lock:
        for filename in files:
            src = ORIGINAL_DIR / filename
            dst = DATA_DIR / filename
            if src.exists():
                shutil.copy2(str(src), str(dst))
        # Clear the action log
        with open(ACTIONS_LOG, "w", encoding="utf-8") as fh:
            fh.write("")
