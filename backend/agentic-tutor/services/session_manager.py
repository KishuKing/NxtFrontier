"""In-memory session store for per-topic independent tutor sessions."""

from copy import deepcopy

sessions: dict[str, dict] = {}


def save_session(session_id: str, data: dict) -> None:
    """Save a new tutor session."""
    sessions[session_id] = deepcopy(data)


def get_session(session_id: str) -> dict | None:
    """Retrieve a tutor session by ID, or None if not found."""
    session = sessions.get(session_id)
    return deepcopy(session) if session is not None else None


def update_session(session_id: str, data: dict) -> None:
    """Update an existing tutor session."""
    sessions[session_id] = deepcopy(data)


def delete_session(session_id: str) -> bool:
    """Delete a tutor session if present."""
    return sessions.pop(session_id, None) is not None


def list_sessions(
    student_id: str | None = None,
    topic_id: str | None = None,
) -> list[dict]:
    """List active or completed sessions filtered optionally by student_id and topic_id."""
    results = []
    for session in sessions.values():
        if student_id and session.get("student_id") != student_id:
            continue
        if topic_id and session.get("topic_id") != topic_id:
            continue
        results.append(deepcopy(session))
    return results
