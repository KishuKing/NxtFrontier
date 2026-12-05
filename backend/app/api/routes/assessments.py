"""Assessment Centre & Adaptive Learning Engine routes with server-side grading."""

from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Header, Query
from pydantic import BaseModel, Field

from app.core.auth import resolve_user_id
from app.services.assessment_service import (
    generate_quiz_session,
    get_adaptive_insights,
    get_assessment_result,
    submit_quiz_session,
)

router = APIRouter(tags=["Assessments & Adaptive Engine"])


class GenerateAssessmentRequest(BaseModel):
    user_id: Optional[UUID] = None
    mode: str = Field(default="topic", description="'topic' or 'module'")
    subject_id: Optional[UUID] = None
    module_id: Optional[UUID] = None
    topic_id: Optional[UUID] = None
    difficulty: Optional[str] = Field(default=None, description="'easy', 'medium', or 'hard'")
    count: int = Field(default=5, ge=1, le=15)
    question_types: Optional[List[str]] = None


class AnswerSubmissionItem(BaseModel):
    question_id: UUID
    selected_answer: str
    response_time_ms: int = 0


class SubmitAssessmentRequest(BaseModel):
    user_id: Optional[UUID] = None
    session_id: UUID
    time_spent_seconds: int = 0
    answers: List[AnswerSubmissionItem]


@router.post("/api/assessments/generate")
@router.post("/api/quiz/generate")
def create_assessment(
    payload: GenerateAssessmentRequest,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Generate a topic-wise or module-wide quiz session without exposing answer keys."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    return generate_quiz_session(
        user_id=uid,
        mode=payload.mode,
        subject_id=str(payload.subject_id) if payload.subject_id else None,
        module_id=str(payload.module_id) if payload.module_id else None,
        topic_id=str(payload.topic_id) if payload.topic_id else None,
        difficulty=payload.difficulty,
        count=payload.count,
        question_types=payload.question_types,
    )


@router.post("/api/assessments/submit")
@router.post("/api/quiz/submit")
def submit_assessment(
    payload: SubmitAssessmentRequest,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Grade submitted answers on the backend, persist results, and run adaptive engine."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    return submit_quiz_session(
        user_id=uid,
        session_id=str(payload.session_id),
        answers=[a.model_dump() for a in payload.answers],
        time_spent_seconds=payload.time_spent_seconds,
    )


@router.get("/api/assessments/results/{attempt_id}")
def get_result(
    attempt_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Retrieve a saved assessment result."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    return get_assessment_result(str(attempt_id), uid)


@router.get("/api/adaptive/insights")
def adaptive_insights(
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Retrieve user's topic mastery records and adaptive learning recommendations."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    return get_adaptive_insights(uid)
