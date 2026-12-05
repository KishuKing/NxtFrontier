"""Per-topic independent Agentic Tutor routes wired to LangGraph, Supabase quizzes, and shared bulk context."""

from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Header, Query
from pydantic import BaseModel, Field

from app.core.auth import resolve_user_id
from app.services.tutor_service import (
    ask_topic_clarification,
    get_session_progress,
    get_session_report,
    get_topic_tutor_session,
    get_tutor_topics_overview,
    start_topic_tutor,
    submit_topic_answer,
)

router = APIRouter(prefix="/api/tutor", tags=["Agentic Tutor"])


class QuizQuestionInput(BaseModel):
    question: str
    concept: str
    student_answer: str
    correct_answer: str
    is_correct: bool


class QuizResultsInput(BaseModel):
    student_id: Optional[str] = None
    topic_id: Optional[str] = None
    topic_name: Optional[str] = None
    questions: List[QuizQuestionInput]


class StartTutorRequest(BaseModel):
    user_id: Optional[UUID] = None
    topic_id: UUID
    attempt_id: Optional[UUID] = None
    quiz_results: Optional[QuizResultsInput] = None
    force_new: bool = False
    practice_all_concepts: bool = False


class AnswerTutorRequest(BaseModel):
    user_id: Optional[UUID] = None
    session_id: str
    student_answer: str


class AskTutorRequest(BaseModel):
    user_id: Optional[UUID] = None
    topic_id: Optional[UUID] = None
    session_id: Optional[str] = None
    message: str
    history: List[Dict[str, Any]] = Field(default_factory=list)


class ChatTutorRequest(BaseModel):
    user_id: Optional[UUID] = None
    session_id: Optional[str] = None
    topic_id: Optional[UUID] = None
    message: str
    history: List[Dict[str, Any]] = Field(default_factory=list)


@router.get("/topics")
def list_tutor_topics(
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """List segregated topics with each topic's independent tutor state and shared bulk context stats."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    return get_tutor_topics_overview(uid)


@router.get("/session")
def get_topic_session(
    topic_id: UUID = Query(...),
    attempt_id: Optional[UUID] = Query(default=None),
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Fetch the active tutor session for a topic, or quiz readiness preview if not started yet."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    return get_topic_tutor_session(
        user_id=uid,
        topic_id=str(topic_id),
        attempt_id=str(attempt_id) if attempt_id else None,
    )


@router.post("/start")
def start_tutor(
    payload: StartTutorRequest,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Start (or resume) a topic's independent Agentic Tutor targeting quiz weaknesses."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    return start_topic_tutor(
        user_id=uid,
        topic_id=str(payload.topic_id),
        attempt_id=str(payload.attempt_id) if payload.attempt_id else None,
        quiz_results=payload.quiz_results.model_dump() if payload.quiz_results else None,
        force_new=payload.force_new,
        practice_all_concepts=payload.practice_all_concepts,
    )


@router.post("/answer")
def submit_answer(
    payload: AnswerTutorRequest,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Evaluate a student's answer, update mastery, and return feedback + next question or report."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    return submit_topic_answer(
        user_id=uid,
        session_id=payload.session_id,
        student_answer=payload.student_answer,
    )


@router.post("/ask")
def ask_clarification(
    payload: AskTutorRequest,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Answer an interactive clarifying doubt grounded in topic notes and shared bulk documents."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    return ask_topic_clarification(
        user_id=uid,
        message=payload.message,
        topic_id=str(payload.topic_id) if payload.topic_id else None,
        session_id=payload.session_id,
        history=payload.history,
    )


@router.post("/chat")
def tutor_chat(
    payload: ChatTutorRequest,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Dual-purpose chat endpoint: evaluates active tutor session answer when session_id is set, else clarifies doubt."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    if payload.session_id:
        return submit_topic_answer(
            user_id=uid,
            session_id=payload.session_id,
            student_answer=payload.message,
        )
    return ask_topic_clarification(
        user_id=uid,
        message=payload.message,
        topic_id=str(payload.topic_id) if payload.topic_id else None,
        history=payload.history,
    )


@router.get("/progress/{session_id}")
def get_progress(
    session_id: str,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Inspect current concept, per-concept mastery progress, and session history."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    return get_session_progress(uid, session_id)


@router.get("/report/{session_id}")
def get_report(
    session_id: str,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Return the structured improvement report for a tutor session."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    return get_session_report(uid, session_id)
