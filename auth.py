"""
Centralized authorization layer.

Rules:
  teen   – can only access their own student record
  parent – can only access students explicitly listed in their parent record
  coach  – can only access students listed in their coach record

Identity verification:
  The caller_id must exist in the correct identity store for the claimed role.
  Claiming role='parent' with a student ID is rejected.
"""

from app.data_store import find_student, find_parent, find_coach


# Identity verification

def verify_caller(caller_id: str, role: str) -> tuple[bool, dict | None, str]:
    """
    Verify that caller_id exists for the given role.

    Returns (is_valid, identity_record, error_message).
    """
    if role == "teen":
        student = find_student(caller_id)
        if student is None:
            return False, None, f"No student record found for caller_id '{caller_id}'."
        return True, student, ""

    elif role == "parent":
        parent = find_parent(caller_id)
        if parent is None:
            return False, None, f"No parent record found for caller_id '{caller_id}'."
        return True, parent, ""

    elif role == "coach":
        coach = find_coach(caller_id)
        if coach is None:
            return False, None, f"No coach record found for caller_id '{caller_id}'."
        return True, coach, ""

    else:
        return False, None, f"Role '{role}' is not recognized."


# Student access check

def can_access_student(caller_id: str, role: str, student_id: str) -> bool:
    """
    Return True if the caller is permitted to access the given student.

    Important: this function does NOT verify that the student exists.
    The caller must handle the not-found case separately.

    Privacy rule: if the student does not exist we still return False so
    that the caller gets a consistent 'forbidden' response rather than
    leaking that the student_id is unknown.
    """
    if role == "teen":
        # A teen can only see themselves
        return caller_id == student_id

    elif role == "parent":
        parent = find_parent(caller_id)
        if parent is None:
            return False
        return student_id in parent.get("student_ids", [])

    elif role == "coach":
        coach = find_coach(caller_id)
        if coach is None:
            return False
        return student_id in coach.get("student_ids", [])

    return False



# Permitted student IDs for a caller


def get_accessible_student_ids(caller_id: str, role: str) -> list[str]:
    """Return all student IDs this caller is permitted to access."""
    if role == "teen":
        return [caller_id]

    elif role == "parent":
        parent = find_parent(caller_id)
        if parent is None:
            return []
        return list(parent.get("student_ids", []))

    elif role == "coach":
        coach = find_coach(caller_id)
        if coach is None:
            return []
        return list(coach.get("student_ids", []))

    return []
