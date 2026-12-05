"""LangGraph mastery-based tutoring workflow: Teach -> Ask -> Evaluate -> Adapt -> Verify Mastery -> Next Concept."""

from typing import Any, TypedDict
from langgraph.graph import END, START, StateGraph

from context_retriever import retrieve_context as retrieve_context_fn
from evaluator import evaluate_answer as evaluate_answer_fn
from mastery_manager import update_mastery as update_mastery_fn
from question_generator import generate_test_question
from report_generator import generate_report as generate_report_fn
from tutor_agent import generate_feedback as generate_feedback_fn
from tutor_agent import generate_tutor_response


class TutorState(TypedDict, total=False):
    action: str  # "start" | "answer"
    session_id: str
    student_id: str
    topic_id: str
    topic_name: str

    quiz_results: dict[str, Any]
    weak_concepts: list[str]
    current_index: int

    current_concept: str
    evaluated_concept: str
    next_concept: str | None
    initial_mistake: dict[str, Any]

    study_context: str
    concept_progress: dict[str, dict[str, Any]]
    current_question: dict[str, str]

    student_answer: str
    evaluation: dict[str, Any]
    tutor_message: str
    tutor_response: str

    history: list[dict[str, Any]]
    status: str  # "active" | "completed"
    route_decision: str  # "retry" | "next_concept" | "complete"
    final_report: dict[str, Any] | None


def route_entry(state: TutorState) -> str:
    """Route graph entry based on whether we are starting or evaluating an answer."""
    if state.get("action") == "answer":
        return "evaluate_answer"
    return "select_concept"


def select_concept_node(state: TutorState) -> dict:
    """Select the weak concept at current_index and locate its initial failed quiz question."""
    weak = state.get("weak_concepts", [])
    idx = state.get("current_index", 0)

    if not weak or idx >= len(weak):
        return {
            "current_concept": "",
            "initial_mistake": {},
        }

    concept = weak[idx]
    mistake = {}
    for q in state.get("quiz_results", {}).get("questions", []):
        if q.get("concept") == concept and not q.get("is_correct"):
            mistake = q
            break

    return {
        "current_concept": concept,
        "initial_mistake": mistake,
    }


def retrieve_context_node(state: TutorState) -> dict:
    """Retrieve concept notes together with shared bulk study material."""
    context = retrieve_context_fn(
        state["current_concept"],
        topic_id=state.get("topic_id"),
    )
    return {"study_context": context}


def teach_node(state: TutorState) -> dict:
    """Generate the initial teaching explanation for the active concept."""
    concept = state["current_concept"]
    explanation = generate_tutor_response(
        concept=concept,
        initial_mistake=state.get("initial_mistake", {}),
        study_context=state.get("study_context", ""),
        chat_history=state.get("history", []),
        student_message="",
    )

    if state.get("route_decision") == "next_concept" and state.get("evaluated_concept"):
        prev = state["evaluated_concept"]
        message = (
            f"Excellent work! You have mastered **{prev}**. "
            f"Let's move on to the next concept: **{concept}**.\n\n"
            f"{explanation}"
        )
    else:
        message = explanation

    return {
        "tutor_message": message,
        "tutor_response": message,
    }


def generate_question_node(state: TutorState) -> dict:
    """Generate a conceptual test question and record it in concept progress and history."""
    concept = state["current_concept"]
    progress = {k: dict(v) for k, v in state.get("concept_progress", {}).items()}
    concept_data = dict(progress.get(concept, {}))
    asked = list(concept_data.get("asked_questions", []))

    question_obj = generate_test_question(
        concept=concept,
        study_context=state.get("study_context", ""),
        previous_questions=asked,
    )

    asked.append(question_obj["question"])
    concept_data["asked_questions"] = asked
    progress[concept] = concept_data

    history = list(state.get("history", []))
    history.append({
        "type": "tutor_turn",
        "concept": concept,
        "tutor_message": state.get("tutor_message", ""),
        "question": question_obj["question"],
    })

    return {
        "current_question": question_obj,
        "concept_progress": progress,
        "history": history,
        "status": "active",
    }


def evaluate_answer_node(state: TutorState) -> dict:
    """Evaluate the student's response against the current question using Gemini."""
    concept = state["current_concept"]
    current_q = state.get("current_question", {})

    evaluation = evaluate_answer_fn(
        concept=concept,
        question=current_q.get("question", ""),
        correct_answer=current_q.get("correct_answer", ""),
        student_answer=state.get("student_answer", ""),
        study_context=state.get("study_context", ""),
    )

    return {
        "evaluated_concept": concept,
        "evaluation": evaluation,
    }


def update_mastery_node(state: TutorState) -> dict:
    """Update mastery score, attempts, consecutive passes, and concept status in Python."""
    concept = state["evaluated_concept"]
    evaluation = state["evaluation"]

    progress = {k: dict(v) for k, v in state.get("concept_progress", {}).items()}
    updated_concept = update_mastery_fn(progress[concept], evaluation)
    progress[concept] = updated_concept

    history = list(state.get("history", []))
    history.append({
        "type": "student_answer",
        "concept": concept,
        "question": state.get("current_question", {}).get("question", ""),
        "student_answer": state.get("student_answer", ""),
        "evaluation": evaluation,
        "mastery_score": updated_concept["mastery_score"],
        "concept_status": updated_concept["status"],
    })

    return {
        "concept_progress": progress,
        "history": history,
    }


def route_progress_node(state: TutorState) -> dict:
    """Decide whether to retry current concept, advance to next weak concept, or complete."""
    concept = state["evaluated_concept"]
    concept_data = state["concept_progress"][concept]
    weak = state.get("weak_concepts", [])
    current_index = state.get("current_index", 0)

    if concept_data.get("status") != "mastered":
        return {
            "route_decision": "retry",
            "next_concept": None,
        }

    # Find the next unmastered weak concept
    next_index = None
    for idx in range(current_index + 1, len(weak)):
        candidate = weak[idx]
        if state["concept_progress"].get(candidate, {}).get("status") != "mastered":
            next_index = idx
            break

    if next_index is not None:
        return {
            "route_decision": "next_concept",
            "current_index": next_index,
            "next_concept": weak[next_index],
        }

    return {
        "route_decision": "complete",
        "next_concept": None,
    }


def route_after_progress(state: TutorState) -> str:
    """Return the conditional edge branch from route_progress."""
    return state["route_decision"]


def generate_feedback_node(state: TutorState) -> dict:
    """Generate adaptive feedback when the student has not yet mastered the concept."""
    concept = state["current_concept"]
    feedback = generate_feedback_fn(
        concept=concept,
        evaluation=state["evaluation"],
        study_context=state.get("study_context", ""),
        previous_question=state.get("current_question", {}).get("question", ""),
        student_answer=state.get("student_answer", ""),
        chat_history=state.get("history", []),
    )

    return {
        "tutor_message": feedback,
        "tutor_response": feedback,
    }


def generate_report_node(state: TutorState) -> dict:
    """Generate the final learning improvement report and mark the session completed."""
    report = generate_report_fn(state)
    topic_label = state.get("topic_name") or state.get("topic_id", "this topic")
    evaluated = state.get("evaluated_concept", "")
    completion_msg = (
        f"Congratulations! You have mastered **{evaluated}** and completed all weak "
        f"concepts in **{topic_label}**."
    )

    history = list(state.get("history", []))
    history.append({
        "type": "session_completed",
        "tutor_message": completion_msg,
        "report": report,
    })

    return {
        "final_report": report,
        "status": "completed",
        "current_question": {},
        "tutor_message": completion_msg,
        "tutor_response": completion_msg,
        "history": history,
    }


builder = StateGraph(TutorState)

builder.add_node("select_concept", select_concept_node)
builder.add_node("retrieve_context", retrieve_context_node)
builder.add_node("teach", teach_node)
builder.add_node("generate_question", generate_question_node)
builder.add_node("evaluate_answer", evaluate_answer_node)
builder.add_node("update_mastery", update_mastery_node)
builder.add_node("route_progress", route_progress_node)
builder.add_node("generate_feedback", generate_feedback_node)
builder.add_node("generate_report", generate_report_node)

builder.add_conditional_edges(
    START,
    route_entry,
    {
        "select_concept": "select_concept",
        "evaluate_answer": "evaluate_answer",
    },
)

builder.add_edge("select_concept", "retrieve_context")
builder.add_edge("retrieve_context", "teach")
builder.add_edge("teach", "generate_question")
builder.add_edge("generate_question", END)

builder.add_edge("evaluate_answer", "update_mastery")
builder.add_edge("update_mastery", "route_progress")
builder.add_conditional_edges(
    "route_progress",
    route_after_progress,
    {
        "retry": "generate_feedback",
        "next_concept": "select_concept",
        "complete": "generate_report",
    },
)

builder.add_edge("generate_feedback", "generate_question")
builder.add_edge("generate_report", END)

tutor_graph = builder.compile()
