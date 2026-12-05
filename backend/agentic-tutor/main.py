"""FastAPI entrypoint for the Mastery-Based Agentic Tutor."""

from uuid import uuid4
from dotenv import load_dotenv

load_dotenv()

from fastapi import Body, FastAPI, HTTPException

from dummy_data import bulk_study_notes, get_quiz_results_for_topic, topics
from mastery_manager import init_concept_progress
from models.schemas import (
    AnswerRequest,
    AnswerResponse,
    ChatRequest,
    ProgressResponse,
    ReportResponse,
    StartTutorRequest,
    StartTutorResponse,
)
from quiz_analyzer import analyze_quiz
from report_generator import generate_report
from services.session_manager import get_session, save_session, update_session
from tutor_graph import tutor_graph

app = FastAPI(
    title="Agentic Tutor API",
    description="Mastery-based per-topic Agentic Tutor backed by LangGraph and Gemini.",
    version="2.0.0",
)


@app.get("/api/tutor/topics")
def list_topics():
    """List segregated topic modules that each have an independent tutor sharing bulk notes."""
    return {
        "shared_context_characters": len(bulk_study_notes.strip()),
        "topics": list(topics.values()),
    }


@app.post("/api/tutor/start", response_model=StartTutorResponse | dict)
def start_tutor(request: StartTutorRequest | None = Body(default=None)):
    """Analyze the initial quiz, initialize concept mastery state, and begin tutoring the weakest concept."""
    req = request or StartTutorRequest()

    if req.quiz_results is not None:
        quiz_data = req.quiz_results.model_dump()
        topic_id = req.topic_id or quiz_data.get("topic_id") or "custom_topic"
        student_id = req.student_id or quiz_data.get("student_id") or "student_101"
    else:
        topic_id = req.topic_id or "tcp_001"
        quiz_data = get_quiz_results_for_topic(topic_id=topic_id, student_id=req.student_id)
        student_id = quiz_data.get("student_id", "student_101")

    topic_name = (
        quiz_data.get("topic_name")
        or topics.get(topic_id, {}).get("topic_name")
        or topic_id
    )

    analysis = analyze_quiz(quiz_data)
    weak_entries = analysis["weak_concepts"]

    if not weak_entries:
        return {
            "message": "No weak concepts detected.",
            "topic_id": topic_id,
            "topic_name": topic_name,
            "status": "completed",
        }

    session_id = str(uuid4())
    weak_concept_names = [item["concept"] for item in weak_entries]
    concept_progress = {
        item["concept"]: init_concept_progress(
            item["concept"],
            initial_accuracy=item["accuracy"],
        )
        for item in weak_entries
    }

    initial_state = {
        "action": "start",
        "session_id": session_id,
        "student_id": student_id,
        "topic_id": topic_id,
        "topic_name": topic_name,
        "quiz_results": quiz_data,
        "weak_concepts": weak_concept_names,
        "current_index": 0,
        "concept_progress": concept_progress,
        "history": [],
        "status": "active",
    }

    result = tutor_graph.invoke(initial_state)
    save_session(session_id, result)

    return StartTutorResponse(
        session_id=session_id,
        student_id=student_id,
        topic_id=topic_id,
        topic_name=topic_name,
        concept=result["current_concept"],
        weak_concepts=weak_concept_names,
        tutor_message=result["tutor_message"],
        question=result["current_question"]["question"],
        status=result["status"],
    )


def _process_answer(session_id: str, student_answer: str) -> AnswerResponse:
    """Shared handler to evaluate a student answer and run one LangGraph mastery cycle."""
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.get("status") == "completed":
        raise HTTPException(
            status_code=400,
            detail="Tutor session is already completed. Fetch /api/tutor/report/{session_id}.",
        )

    invoke_state = {
        **session,
        "action": "answer",
        "student_answer": student_answer,
    }

    result = tutor_graph.invoke(invoke_state)
    update_session(session_id, result)

    evaluation = result.get("evaluation", {})
    evaluated_concept = result.get("evaluated_concept", result.get("current_concept", ""))
    evaluated_progress = result["concept_progress"][evaluated_concept]
    next_question = result.get("current_question", {}).get("question") or None

    return AnswerResponse(
        session_id=session_id,
        is_correct=bool(evaluation.get("is_correct", False)),
        understanding_score=int(evaluation.get("understanding_score", 0)),
        misconception=str(evaluation.get("misconception", "")),
        evaluation_feedback=str(evaluation.get("feedback", "")),
        mastery_score=int(evaluated_progress.get("mastery_score", 0)),
        concept_status=str(evaluated_progress.get("status", "weak")),
        evaluated_concept=evaluated_concept,
        current_concept=result.get("current_concept", ""),
        next_concept=result.get("next_concept"),
        tutor_message=result.get("tutor_message", ""),
        next_question=next_question,
        status=result.get("status", "active"),
        report=result.get("final_report"),
    )


@app.post("/api/tutor/answer", response_model=AnswerResponse)
def submit_answer(request: AnswerRequest):
    """Evaluate the student's answer, update mastery, and return feedback + next question or report."""
    return _process_answer(request.session_id, request.student_answer)


@app.post("/api/tutor/chat", response_model=AnswerResponse)
def tutor_chat(request: ChatRequest):
    """Backwards-compatible alias for /api/tutor/answer."""
    return _process_answer(request.session_id, request.message)


@app.get("/api/tutor/report/{session_id}", response_model=ReportResponse)
def get_tutor_report(session_id: str):
    """Return the structured improvement report for a tutor session."""
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    report = session.get("final_report") or generate_report(session)
    return ReportResponse(**report)


@app.get("/api/tutor/progress/{session_id}", response_model=ProgressResponse)
def tutor_progress(session_id: str):
    """Inspect current concept, per-concept mastery progress, and session history."""
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    return ProgressResponse(
        session_id=session_id,
        student_id=session.get("student_id", ""),
        topic_id=session.get("topic_id", ""),
        topic_name=session.get("topic_name", ""),
        status=session.get("status", "active"),
        current_concept=session.get("current_concept", ""),
        weak_concepts=session.get("weak_concepts", []),
        concept_progress=session.get("concept_progress", {}),
        current_question=session.get("current_question", {}),
        history=session.get("history", []),
    )
