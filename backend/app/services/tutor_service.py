"""Per-topic independent Agentic Tutor session orchestration backed by Supabase quizzes & shared bulk context."""

import json
import tempfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import HTTPException, status

from app.core.supabase_client import get_supabase_client
from app.services.tutor_context import build_tutor_context
from app.services.tutor_engine import (
    analyze_quiz,
    answer_clarifying_question,
    generate_report,
    init_concept_progress,
    tutor_graph,
)

# Per-topic independent session store (isolated per user_id + topic_id, persisted across reloads)
_SESSION_CACHE_PATH = Path(tempfile.gettempdir()) / "learnsphere_tutor_sessions.json"
_sessions: Dict[str, Dict[str, Any]] = {}
_topic_session_index: Dict[tuple[str, str], str] = {}


def _load_persisted_sessions() -> None:
    if not _SESSION_CACHE_PATH.exists():
        return
    try:
        raw = json.loads(_SESSION_CACHE_PATH.read_text(encoding="utf-8"))
        for sid, data in (raw.get("sessions") or {}).items():
            if isinstance(data, dict):
                _sessions[sid] = data
                uid = data.get("student_id")
                tid = data.get("topic_id")
                if uid and tid:
                    _topic_session_index[(uid, tid)] = sid
    except Exception:
        pass


def _persist_sessions() -> None:
    try:
        _SESSION_CACHE_PATH.write_text(
            json.dumps({"sessions": _sessions}, default=str),
            encoding="utf-8",
        )
    except Exception:
        pass


_load_persisted_sessions()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def clear_tutor_sessions() -> None:
    """Clear in-memory tutor sessions (primarily for unit tests)."""
    _sessions.clear()
    _topic_session_index.clear()


def _save_session(session_id: str, user_id: str, topic_id: str, data: Dict[str, Any]) -> None:
    _sessions[session_id] = deepcopy(data)
    _topic_session_index[(user_id, topic_id)] = session_id
    _persist_sessions()


def _get_session_for_user(session_id: str, user_id: str) -> Dict[str, Any]:
    session = _sessions.get(session_id)
    if session is None or session.get("student_id") != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tutor session not found.",
        )
    return deepcopy(session)


def _fetch_latest_topic_quiz(
    sb: Any,
    user_id: str,
    topic_id: str,
    attempt_id: Optional[str] = None,
) -> tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Fetch either a specific quiz attempt or the latest attempt for (user_id, topic_id) and its question_responses."""
    if attempt_id:
        att_res = (
            sb.table("quiz_attempts")
            .select("*")
            .eq("id", attempt_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
    else:
        att_res = (
            sb.table("quiz_attempts")
            .select("*")
            .eq("user_id", user_id)
            .eq("topic_id", topic_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )

    if not att_res.data:
        return None, None

    attempt = att_res.data[0]
    aid = attempt["id"]
    resp_rows = (
        sb.table("question_responses")
        .select("*")
        .eq("attempt_id", aid)
        .eq("user_id", user_id)
        .order("created_at")
        .execute()
        .data
        or []
    )

    if not resp_rows:
        return attempt, None

    # Filter to topic-matching questions if this was a module-wide attempt
    matching_rows = [
        r for r in resp_rows
        if not r.get("topic_id") or r.get("topic_id") == topic_id
    ] or resp_rows

    questions = [
        {
            "question": r.get("question_text") or "",
            "concept": r.get("concept_tag") or r.get("topic") or attempt.get("topic") or "Core Concept",
            "student_answer": r.get("user_answer") or "",
            "correct_answer": r.get("correct_answer") or "",
            "is_correct": bool(r.get("is_correct")),
        }
        for r in matching_rows
    ]

    quiz_data = {
        "student_id": user_id,
        "topic_id": topic_id,
        "topic_name": attempt.get("topic") or topic_id,
        "attempt_id": aid,
        "score": attempt.get("score"),
        "questions": questions,
    }
    return attempt, quiz_data


def _sync_mastery_on_completion(user_id: str, session: Dict[str, Any], report: Dict[str, Any]) -> None:
    """Update Supabase topic_mastery once the student completes mastery tutoring for a topic."""
    sb = get_supabase_client()
    topic_id = session.get("topic_id")
    if not topic_id:
        return

    topic_res = (
        sb.table("topics")
        .select("id, title, subject_id")
        .eq("id", topic_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not topic_res.data:
        return
    topic = topic_res.data[0]
    subj_res = (
        sb.table("subjects")
        .select("name")
        .eq("id", topic["subject_id"])
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    subject_name = subj_res.data[0]["name"] if subj_res.data else "General"

    new_score = float(max(70, min(100, int(report.get("average_mastery") or 80))))
    existing = (
        sb.table("topic_mastery")
        .select("*")
        .eq("user_id", user_id)
        .eq("subject", subject_name)
        .eq("topic", topic["title"])
        .limit(1)
        .execute()
    )
    if existing.data:
        prev = existing.data[0]
        best_score = max(float(prev.get("mastery_score") or 0), new_score)
        sb.table("topic_mastery").update(
            {
                "topic_id": topic_id,
                "subject_id": topic["subject_id"],
                "mastery_score": best_score,
                "status": "mastered" if report.get("completed") else "learning",
                "weak_prerequisites": [],
                "last_practiced_at": _now_iso(),
            }
        ).eq("id", prev["id"]).execute()
    else:
        sb.table("topic_mastery").insert(
            {
                "user_id": user_id,
                "subject_id": topic["subject_id"],
                "topic_id": topic_id,
                "subject": subject_name,
                "topic": topic["title"],
                "mastery_score": new_score,
                "attempts_count": int(report.get("total_attempts") or 1),
                "correct_count": int(report.get("mastered_count") or 1),
                "status": "mastered" if report.get("completed") else "learning",
                "weak_prerequisites": [],
                "recommended_difficulty": "medium",
                "last_practiced_at": _now_iso(),
            }
        ).execute()


def get_tutor_topics_overview(user_id: str) -> Dict[str, Any]:
    """Return all user topics with independent tutor state, latest quiz info, and shared bulk context stats."""
    sb = get_supabase_client()

    docs = (
        sb.table("documents")
        .select("id, file_name, title, subject")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    chunks_res = (
        sb.table("document_chunks")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .execute()
    )
    shared_chunk_count = chunks_res.count if chunks_res.count is not None else len(chunks_res.data or [])

    topics = (
        sb.table("topics")
        .select("id, title, description, difficulty, subject_id, module_id, key_concepts, sort_order")
        .eq("user_id", user_id)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    subjects = (
        sb.table("subjects")
        .select("id, name")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    subj_map = {s["id"]: s["name"] for s in subjects}

    attempts = (
        sb.table("quiz_attempts")
        .select("id, topic_id, score, total_questions, created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    latest_attempt_by_topic: Dict[str, Dict[str, Any]] = {}
    for a in attempts:
        tid = a.get("topic_id")
        if tid and tid not in latest_attempt_by_topic:
            latest_attempt_by_topic[tid] = a

    enriched_topics: List[Dict[str, Any]] = []
    for t in topics:
        tid = t["id"]
        sid = _topic_session_index.get((user_id, tid))
        sess = _sessions.get(sid) if sid else None
        latest_att = latest_attempt_by_topic.get(tid)
        enriched_topics.append(
            {
                "topic_id": tid,
                "topic_name": t["title"],
                "subject_name": subj_map.get(t.get("subject_id"), "General"),
                "description": t.get("description") or "",
                "difficulty": t.get("difficulty") or "medium",
                "key_concepts": t.get("key_concepts") or [],
                "latest_attempt_id": latest_att["id"] if latest_att else None,
                "latest_quiz_score": latest_att.get("score") if latest_att else None,
                "active_session_id": sid if sess else None,
                "tutor_status": sess.get("status") if sess else None,
                "current_concept": sess.get("current_concept") if sess else None,
                "weak_concepts": sess.get("weak_concepts", []) if sess else [],
            }
        )

    return {
        "shared_document_count": len(docs),
        "shared_chunk_count": shared_chunk_count,
        "shared_documents": [
            {
                "id": d["id"],
                "file_name": d.get("file_name") or d.get("title") or d["id"],
                "subject": d.get("subject") or "General",
            }
            for d in docs
        ],
        "topics": enriched_topics,
    }


def _format_session_snapshot(session: Dict[str, Any], attempt: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return full inspectable state for a topic's independent tutor session."""
    return {
        "session_id": session["session_id"],
        "student_id": session["student_id"],
        "topic_id": session["topic_id"],
        "topic_name": session["topic_name"],
        "attempt_id": session.get("attempt_id") or (attempt["id"] if attempt else None),
        "latest_quiz_score": session.get("latest_quiz_score") if "latest_quiz_score" in session else (attempt.get("score") if attempt else None),
        "concept": session.get("current_concept", ""),
        "current_concept": session.get("current_concept", ""),
        "weak_concepts": session.get("weak_concepts", []),
        "failed_questions": session.get("failed_questions", []),
        "concept_progress": session.get("concept_progress", {}),
        "tutor_message": session.get("tutor_message", ""),
        "question": (session.get("current_question") or {}).get("question", ""),
        "current_question": {"question": (session.get("current_question") or {}).get("question", "")},
        "history": session.get("history", []),
        "status": session.get("status", "active"),
        "report": session.get("final_report"),
        "shared_document_count": session.get("shared_document_count", 0),
        "shared_context_characters": session.get("shared_context_characters", 0),
        "topic_sources": session.get("topic_sources", []),
    }


def get_topic_tutor_session(
    user_id: str,
    topic_id: str,
    attempt_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return existing independent tutor session for a topic, or quiz readiness preview if not started yet."""
    sb = get_supabase_client()
    topic_res = (
        sb.table("topics")
        .select("id, title, description, subject_id, key_concepts")
        .eq("id", topic_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not topic_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    topic = topic_res.data[0]

    existing_sid = _topic_session_index.get((user_id, topic_id))
    if existing_sid and existing_sid in _sessions:
        sess = deepcopy(_sessions[existing_sid])
        # If caller explicitly asked about a newer/different attempt_id, surface preview unless same attempt
        if not attempt_id or sess.get("attempt_id") == attempt_id:
            return _format_session_snapshot(sess)

    attempt, quiz_data = _fetch_latest_topic_quiz(sb, user_id, topic_id, attempt_id=attempt_id)
    ctx_meta = build_tutor_context(user_id=user_id, topic_id=topic_id, concept="")

    if not quiz_data:
        return {
            "session_id": None,
            "status": "no_quiz",
            "topic_id": topic_id,
            "topic_name": topic["title"],
            "attempt_id": None,
            "latest_quiz_score": None,
            "weak_concepts": [],
            "failed_questions": [],
            "key_concepts": topic.get("key_concepts") or [],
            "shared_document_count": ctx_meta["shared_document_count"],
            "shared_context_characters": ctx_meta["shared_context_characters"],
            "topic_sources": ctx_meta["topic_sources"],
            "message": "No quiz attempt found for this topic yet. Take the topic quiz first so the tutor can target your weak concepts, or start guided concept practice.",
        }

    analysis = analyze_quiz(quiz_data)
    weak_entries = analysis["weak_concepts"]
    failed_questions = [q for q in quiz_data["questions"] if not q.get("is_correct")]

    return {
        "session_id": None,
        "status": "ready" if weak_entries else "all_mastered",
        "topic_id": topic_id,
        "topic_name": topic["title"],
        "attempt_id": quiz_data.get("attempt_id"),
        "latest_quiz_score": quiz_data.get("score"),
        "weak_concepts": [w["concept"] for w in weak_entries],
        "concept_breakdown": analysis["concept_breakdown"],
        "failed_questions": failed_questions,
        "key_concepts": topic.get("key_concepts") or [],
        "shared_document_count": ctx_meta["shared_document_count"],
        "shared_context_characters": ctx_meta["shared_context_characters"],
        "topic_sources": ctx_meta["topic_sources"],
        "message": (
            f"Found {len(weak_entries)} weak concept(s) from your latest quiz."
            if weak_entries
            else "Great job! No weak concepts detected in your latest quiz for this topic."
        ),
    }


def start_topic_tutor(
    user_id: str,
    topic_id: str,
    attempt_id: Optional[str] = None,
    quiz_results: Optional[Dict[str, Any]] = None,
    force_new: bool = False,
    practice_all_concepts: bool = False,
) -> Dict[str, Any]:
    """Start (or resume) a topic's independent Agentic Tutor session grounded in quiz gaps + shared bulk context."""
    sb = get_supabase_client()

    topic_res = (
        sb.table("topics")
        .select("id, title, description, subject_id, key_concepts")
        .eq("id", topic_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not topic_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    topic = topic_res.data[0]
    topic_name = topic["title"]

    # Reuse active independent session for this topic unless force_new or custom quiz/attempt is requested
    existing_sid = _topic_session_index.get((user_id, topic_id))
    if not force_new and not quiz_results and existing_sid and existing_sid in _sessions:
        existing_sess = _sessions[existing_sid]
        if (not attempt_id or existing_sess.get("attempt_id") == attempt_id) and existing_sess.get("status") == "active":
            return _format_session_snapshot(deepcopy(existing_sess))

    attempt_row: Optional[Dict[str, Any]] = None
    if quiz_results is not None:
        quiz_data = dict(quiz_results)
        quiz_data.setdefault("topic_id", topic_id)
        quiz_data.setdefault("topic_name", topic_name)
        quiz_data.setdefault("student_id", user_id)
    else:
        attempt_row, quiz_data = _fetch_latest_topic_quiz(sb, user_id, topic_id, attempt_id=attempt_id)

    ctx_meta = build_tutor_context(user_id=user_id, topic_id=topic_id, concept="")

    if quiz_data is None:
        if not practice_all_concepts:
            return {
                "session_id": None,
                "topic_id": topic_id,
                "topic_name": topic_name,
                "status": "no_quiz",
                "weak_concepts": [],
                "key_concepts": topic.get("key_concepts") or [],
                "shared_document_count": ctx_meta["shared_document_count"],
                "shared_context_characters": ctx_meta["shared_context_characters"],
                "message": "No quiz taken for this topic yet. Complete the topic quiz first, or choose guided concept practice.",
            }
        # Guided practice fallback using topic's key concepts
        concepts = list(topic.get("key_concepts") or []) or [topic_name]
        quiz_data = {
            "student_id": user_id,
            "topic_id": topic_id,
            "topic_name": topic_name,
            "questions": [
                {
                    "question": f"Explain {c} in the context of {topic_name}.",
                    "concept": c,
                    "student_answer": "",
                    "correct_answer": "",
                    "is_correct": False,
                }
                for c in concepts[:4]
            ],
        }

    analysis = analyze_quiz(quiz_data)
    weak_entries = analysis["weak_concepts"]

    if not weak_entries and practice_all_concepts:
        # Practice all concepts present in quiz or topic key_concepts
        all_concepts = list(analysis["concept_breakdown"].keys()) or list(topic.get("key_concepts") or [topic_name])
        weak_entries = [
            {
                "concept": c,
                "accuracy": analysis["concept_breakdown"].get(c, {}).get("accuracy", 100.0),
                "status": "practicing",
                "failed_questions": [],
            }
            for c in all_concepts[:4]
        ]

    if not weak_entries:
        return {
            "session_id": None,
            "topic_id": topic_id,
            "topic_name": topic_name,
            "attempt_id": quiz_data.get("attempt_id"),
            "latest_quiz_score": quiz_data.get("score"),
            "status": "all_mastered",
            "weak_concepts": [],
            "shared_document_count": ctx_meta["shared_document_count"],
            "shared_context_characters": ctx_meta["shared_context_characters"],
            "message": "No weak concepts detected in your latest quiz for this topic!",
        }

    session_id = str(uuid4())
    weak_concept_names = [item["concept"] for item in weak_entries]
    failed_questions = [q for q in quiz_data.get("questions", []) if not q.get("is_correct")]
    concept_progress = {
        item["concept"]: init_concept_progress(
            item["concept"],
            initial_accuracy=item["accuracy"],
        )
        for item in weak_entries
    }

    initial_state: Dict[str, Any] = {
        "action": "start",
        "session_id": session_id,
        "student_id": user_id,
        "topic_id": topic_id,
        "topic_name": topic_name,
        "attempt_id": quiz_data.get("attempt_id") or (attempt_row["id"] if attempt_row else None),
        "latest_quiz_score": quiz_data.get("score") if "score" in quiz_data else (attempt_row.get("score") if attempt_row else None),
        "quiz_results": quiz_data,
        "failed_questions": failed_questions,
        "weak_concepts": weak_concept_names,
        "current_index": 0,
        "concept_progress": concept_progress,
        "history": [],
        "status": "active",
    }

    result = tutor_graph.invoke(initial_state)
    _save_session(session_id, user_id, topic_id, result)
    return _format_session_snapshot(result, attempt_row)


def submit_topic_answer(user_id: str, session_id: str, student_answer: str) -> Dict[str, Any]:
    """Evaluate a student's answer in an active topic tutor session and advance mastery."""
    session = _get_session_for_user(session_id, user_id)

    if session.get("status") == "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tutor session is already completed. Fetch /api/tutor/report/{session_id}.",
        )

    invoke_state = {
        **session,
        "action": "answer",
        "student_answer": student_answer,
    }
    result = tutor_graph.invoke(invoke_state)
    _save_session(session_id, user_id, session["topic_id"], result)

    if result.get("status") == "completed" and result.get("final_report"):
        try:
            _sync_mastery_on_completion(user_id, result, result["final_report"])
        except Exception:
            # Non-fatal if DB sync fails; report is still returned cleanly
            pass

    evaluation = result.get("evaluation", {})
    evaluated_concept = result.get("evaluated_concept", result.get("current_concept", ""))
    evaluated_progress = result["concept_progress"][evaluated_concept]
    next_question = (result.get("current_question") or {}).get("question") or None

    return {
        "session_id": session_id,
        "topic_id": result.get("topic_id"),
        "is_correct": bool(evaluation.get("is_correct", False)),
        "understanding_score": int(evaluation.get("understanding_score", 0)),
        "misconception": str(evaluation.get("misconception", "")),
        "evaluation_feedback": str(evaluation.get("feedback", "")),
        "mastery_score": int(evaluated_progress.get("mastery_score", 0)),
        "consecutive_passes": int(evaluated_progress.get("consecutive_passes", 0)),
        "concept_status": str(evaluated_progress.get("status", "weak")),
        "evaluated_concept": evaluated_concept,
        "current_concept": result.get("current_concept", ""),
        "next_concept": result.get("next_concept"),
        "concept_progress": result.get("concept_progress", {}),
        "tutor_message": result.get("tutor_message", ""),
        "question": next_question or "",
        "next_question": next_question,
        "history": result.get("history", []),
        "status": result.get("status", "active"),
        "report": result.get("final_report"),
    }


def ask_topic_clarification(
    user_id: str,
    message: str,
    topic_id: Optional[str] = None,
    session_id: Optional[str] = None,
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Answer a student's clarifying question grounded in the topic + shared bulk context."""
    current_concept = ""
    effective_topic_id = topic_id
    effective_history = history or []

    if session_id:
        sess = _get_session_for_user(session_id, user_id)
        effective_topic_id = effective_topic_id or sess.get("topic_id")
        current_concept = sess.get("current_concept", "")
        if not effective_history:
            effective_history = sess.get("history", [])

    return answer_clarifying_question(
        user_id=user_id,
        topic_id=effective_topic_id,
        message=message,
        current_concept=current_concept,
        history=effective_history,
    )


def get_session_progress(user_id: str, session_id: str) -> Dict[str, Any]:
    """Return progress and history for a specific tutor session."""
    session = _get_session_for_user(session_id, user_id)
    return _format_session_snapshot(session)


def get_session_report(user_id: str, session_id: str) -> Dict[str, Any]:
    """Return the structured improvement report for a tutor session."""
    session = _get_session_for_user(session_id, user_id)
    return session.get("final_report") or generate_report(session)
