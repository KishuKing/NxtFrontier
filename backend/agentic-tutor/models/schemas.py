"""Pydantic schemas for the Agentic Tutor FastAPI endpoints."""

from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class QuizQuestionInput(BaseModel):
    question: str
    concept: str
    student_answer: str
    correct_answer: str
    is_correct: bool


class QuizResultsInput(BaseModel):
    student_id: str = "student_101"
    topic_id: str = "tcp_001"
    topic_name: str | None = None
    questions: list[QuizQuestionInput]


class StartTutorRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "student_id": "student_101",
                "topic_id": "tcp_001",
            }
        }
    )

    student_id: str | None = Field(
        default=None,
        description="Student ID. Defaults to dummy student if omitted.",
    )
    topic_id: str | None = Field(
        default="tcp_001",
        description="Topic module ID (e.g. tcp_001, osi_001, ip_001).",
    )
    quiz_results: QuizResultsInput | None = Field(
        default=None,
        description="Optional custom quiz results; omit to use dummy_data.",
    )


class StartTutorResponse(BaseModel):
    session_id: str
    student_id: str
    topic_id: str
    topic_name: str
    concept: str
    weak_concepts: list[str]
    tutor_message: str
    question: str
    status: str


class AnswerRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "session_id": "paste-session-id-from-start",
                "student_answer": "TCP uses SYN, SYN-ACK, and ACK to establish a connection.",
            }
        }
    )

    session_id: str
    student_answer: str


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ConceptReportItem(BaseModel):
    concept: str
    initial_accuracy: float
    mastery_score: int
    improvement: float
    attempts: int
    consecutive_passes: int
    status: str


class ReportResponse(BaseModel):
    session_id: str
    student_id: str
    topic: str
    topic_name: str
    average_initial_accuracy: float
    average_mastery: int
    average_improvement: float
    total_concepts: int
    mastered_count: int
    total_attempts: int
    concepts: list[ConceptReportItem]
    completed: bool


class AnswerResponse(BaseModel):
    session_id: str
    is_correct: bool
    understanding_score: int
    misconception: str
    evaluation_feedback: str
    mastery_score: int
    concept_status: str
    evaluated_concept: str
    current_concept: str
    next_concept: str | None = None
    tutor_message: str
    next_question: str | None = None
    status: str
    report: ReportResponse | None = None


class ProgressResponse(BaseModel):
    session_id: str
    student_id: str
    topic_id: str
    topic_name: str
    status: str
    current_concept: str
    weak_concepts: list[str]
    concept_progress: dict[str, Any]
    current_question: dict[str, Any]
    history: list[dict[str, Any]]
