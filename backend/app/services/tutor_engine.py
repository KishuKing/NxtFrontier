"""LangGraph mastery-based Agentic Tutor engine integrated with LearnSphere Gemini client & shared context."""

from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.core.gemini_client import generate_structured_json, generate_text
from app.services.tutor_context import build_tutor_context

MASTERY_PASS_SCORE = 80
PRACTICE_PASS_SCORE = 60
REQUIRED_CONSECUTIVE_PASSES = 2


class EvaluationResultAI(BaseModel):
    """Structured Gemini evaluation of a student's tutor answer."""

    is_correct: bool
    understanding_score: int = Field(ge=0, le=100)
    misconception: str = ""
    feedback: str = ""


class VerificationQuestionAI(BaseModel):
    """Single conceptual verification question generated from study material."""

    question: str
    correct_answer: str


def analyze_quiz(quiz_results: Dict[str, Any], mastery_threshold: float = 70.0) -> Dict[str, Any]:
    """Analyze quiz questions by concept and return weak concepts sorted lowest accuracy first."""
    concept_scores: Dict[str, Dict[str, Any]] = {}

    for question in quiz_results.get("questions", []):
        concept = str(question.get("concept") or "Core Concept").strip() or "Core Concept"
        if concept not in concept_scores:
            concept_scores[concept] = {
                "total": 0,
                "correct": 0,
                "failed_questions": [],
            }

        concept_scores[concept]["total"] += 1
        if question.get("is_correct"):
            concept_scores[concept]["correct"] += 1
        else:
            concept_scores[concept]["failed_questions"].append(
                {
                    "question": question.get("question", ""),
                    "student_answer": question.get("student_answer", ""),
                    "correct_answer": question.get("correct_answer", ""),
                }
            )

    weak_concepts: List[Dict[str, Any]] = []
    concept_breakdown: Dict[str, Dict[str, Any]] = {}

    for concept, data in concept_scores.items():
        total = data["total"]
        accuracy = round((data["correct"] / total) * 100, 2) if total else 0.0
        concept_breakdown[concept] = {
            "total": total,
            "correct": data["correct"],
            "accuracy": accuracy,
            "failed_count": len(data["failed_questions"]),
        }
        if accuracy < mastery_threshold:
            weak_concepts.append(
                {
                    "concept": concept,
                    "accuracy": accuracy,
                    "status": "weak",
                    "failed_questions": data["failed_questions"],
                }
            )

    weak_concepts.sort(key=lambda x: x["accuracy"])

    return {
        "weak_concepts": weak_concepts,
        "total_weak_concepts": len(weak_concepts),
        "concept_breakdown": concept_breakdown,
    }


def init_concept_progress(concept: str, initial_accuracy: float = 0.0) -> Dict[str, Any]:
    """Initialize mastery tracking state for a weak concept."""
    return {
        "concept": concept,
        "initial_accuracy": initial_accuracy,
        "attempts": 0,
        "mastery_score": 0,
        "latest_score": 0,
        "consecutive_passes": 0,
        "status": "weak",
        "last_misconception": "",
        "asked_questions": [],
    }


def update_mastery(concept_data: Dict[str, Any], evaluation: Dict[str, Any]) -> Dict[str, Any]:
    """Update concept mastery metrics deterministically from an evaluation result."""
    updated = dict(concept_data)
    score = max(0, min(100, int(evaluation.get("understanding_score", 0))))
    attempts = int(updated.get("attempts", 0)) + 1
    prev_mastery = int(updated.get("mastery_score", 0))

    updated["attempts"] = attempts
    updated["latest_score"] = score
    updated["last_misconception"] = str(evaluation.get("misconception") or "").strip()

    if score >= MASTERY_PASS_SCORE and evaluation.get("is_correct", True):
        updated["consecutive_passes"] = int(updated.get("consecutive_passes", 0)) + 1
    else:
        updated["consecutive_passes"] = 0

    updated["mastery_score"] = round((prev_mastery * (attempts - 1) + score) / attempts)

    if updated["consecutive_passes"] >= REQUIRED_CONSECUTIVE_PASSES:
        updated["status"] = "mastered"
    elif score >= PRACTICE_PASS_SCORE:
        updated["status"] = "practicing"
    else:
        updated["status"] = "weak"

    return updated


def generate_report(session: Dict[str, Any]) -> Dict[str, Any]:
    """Build a concept-by-concept improvement report comparing initial quiz accuracy vs tutoring mastery."""
    report: List[Dict[str, Any]] = []
    total_attempts = 0

    for concept, data in session.get("concept_progress", {}).items():
        initial_acc = round(float(data.get("initial_accuracy", 0.0)), 2)
        mastery_score = int(data.get("mastery_score", 0))
        attempts = int(data.get("attempts", 0))
        total_attempts += attempts

        report.append(
            {
                "concept": concept,
                "initial_accuracy": initial_acc,
                "mastery_score": mastery_score,
                "improvement": round(mastery_score - initial_acc, 2),
                "attempts": attempts,
                "consecutive_passes": int(data.get("consecutive_passes", 0)),
                "status": data.get("status", "weak"),
            }
        )

    total = len(report)
    if total:
        average_mastery = round(sum(x["mastery_score"] for x in report) / total)
        average_initial = round(sum(x["initial_accuracy"] for x in report) / total, 2)
        average_improvement = round(average_mastery - average_initial, 2)
    else:
        average_mastery = 0
        average_initial = 0.0
        average_improvement = 0.0

    mastered_count = sum(1 for x in report if x["status"] == "mastered")

    return {
        "session_id": session.get("session_id", ""),
        "student_id": session.get("student_id", ""),
        "topic": session.get("topic_id", ""),
        "topic_name": session.get("topic_name", session.get("topic_id", "")),
        "average_initial_accuracy": average_initial,
        "average_mastery": average_mastery,
        "average_improvement": average_improvement,
        "total_concepts": total,
        "mastered_count": mastered_count,
        "total_attempts": total_attempts,
        "concepts": report,
        "completed": total > 0 and mastered_count == total,
    }


def evaluate_answer(
    concept: str,
    question: str,
    correct_answer: str,
    student_answer: str,
    study_context: str = "",
) -> Dict[str, Any]:
    """Evaluate a student's answer using structured JSON output from Gemini."""
    if not student_answer or not student_answer.strip():
        return {
            "is_correct": False,
            "understanding_score": 0,
            "misconception": "No answer was provided.",
            "feedback": "Please share your answer so we can work through the concept together.",
        }

    context_block = f"\nStudy Material:\n{study_context}\n" if study_context else ""
    prompt = f"""You are an educational answer evaluator.

Concept: {concept}
Question: {question}
Expected Answer: {correct_answer}
Student Answer: {student_answer}
{context_block}
Evaluate the student's conceptual understanding.
Rules:
- understanding_score must be an integer between 0 and 100.
- Accept answers with equivalent meaning; do not require exact wording.
- Identify conceptual misunderstandings clearly in "misconception" (empty string if none).
- Set is_correct to true when understanding_score >= 70, and false otherwise."""

    parsed, _ = generate_structured_json(
        prompt=prompt,
        response_schema=EvaluationResultAI,
        system_instruction="You are a fair, accurate academic answer evaluator.",
    )
    score = max(0, min(100, int(parsed.understanding_score)))
    is_correct = bool(parsed.is_correct if score >= 70 or not parsed.is_correct else score >= 70)
    if score >= 70:
        is_correct = True
    elif score < 70:
        is_correct = False

    return {
        "is_correct": is_correct,
        "understanding_score": score,
        "misconception": (parsed.misconception or "").strip(),
        "feedback": (parsed.feedback or "").strip()
        or ("Good understanding!" if is_correct else "Let's review this concept again."),
    }


def generate_test_question(
    concept: str,
    study_context: str,
    previous_questions: Optional[List[str]] = None,
) -> Dict[str, str]:
    """Generate one conceptual verification question grounded in the topic & shared bulk notes."""
    previous_questions = previous_questions or []
    avoid_block = ""
    if previous_questions:
        formatted = "\n".join(f"- {q}" for q in previous_questions[-5:])
        avoid_block = f"\nAlready Asked Questions (DO NOT repeat or trivially rephrase):\n{formatted}\n"

    prompt = f"""Generate ONE conceptual question to verify a student's understanding of "{concept}".

Study Material:
{study_context}
{avoid_block}
Rules:
- Test conceptual understanding, not rote memorization.
- Keep it clear and answerable in 1-4 sentences.
- Ground it strictly in the provided study material.
- Ask a fresh question different from any already asked questions."""

    parsed, _ = generate_structured_json(
        prompt=prompt,
        response_schema=VerificationQuestionAI,
        system_instruction="You are an expert tutor writing targeted mastery-check questions.",
    )
    question = (parsed.question or "").strip() or (
        f"In your own words, how does {concept} work and why is it important?"
    )
    correct_answer = (parsed.correct_answer or "").strip() or (
        f"A clear explanation of {concept} consistent with the study material."
    )
    return {"question": question, "correct_answer": correct_answer}


def generate_tutor_response(
    concept: str,
    initial_mistake: Dict[str, Any],
    study_context: str,
    chat_history: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Generate the initial personalized teaching explanation targeting the student's quiz mistake."""
    chat_history = chat_history or []

    if initial_mistake:
        interaction = f"""Begin teaching this concept immediately.

The student previously missed this quiz question:
- Question: {initial_mistake.get('question', 'N/A')}
- Student's answer: {initial_mistake.get('student_answer', 'N/A')}
- Correct answer: {initial_mistake.get('correct_answer', 'N/A')}

Gently point out the likely misconception behind their quiz answer and explain the concept clearly
using simple language, a concrete example or analogy, and connections to their uploaded notes."""
    else:
        interaction = """Begin teaching this concept clearly from the ground up using simple
language, a concrete example or analogy, and the uploaded study material."""

    prompt = f"""You are a personalized Agentic Learning Tutor for a specific topic module.

CURRENT CONCEPT:
{concept}

RELEVANT TOPIC & SHARED BULK STUDY MATERIAL:
{study_context}

RECENT CONVERSATION:
{chat_history[-4:]}

CURRENT TASK:
{interaction}

TEACHING RULES:
1. Teach only this single concept clearly and interactively.
2. Use simple, approachable language with a practical analogy or worked example.
3. Stay faithful to the student's uploaded study material (topic focus + shared bulk notes).
4. Do NOT write a quiz/test question inside this message (the system presents the verification question separately).
5. End with a brief encouraging transition like "Let's check your understanding with a quick question." """

    text, _ = generate_text(
        prompt=prompt,
        system_instruction="You are an encouraging, crystal-clear personal AI tutor.",
    )
    return text


def generate_feedback(
    concept: str,
    evaluation: Dict[str, Any],
    study_context: str,
    previous_question: str = "",
    student_answer: str = "",
    chat_history: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Generate adaptive feedback based on the evaluator's score and misconception."""
    score = int(evaluation.get("understanding_score", 0))
    misconception = evaluation.get("misconception", "")
    eval_feedback = evaluation.get("feedback", "")
    chat_history = chat_history or []

    if score < 60:
        instruction = f"""The student has not understood the concept yet (score: {score}/100).
Misconception: {misconception or 'Unclear or incomplete understanding.'}

Explain the concept again using a COMPLETELY DIFFERENT example or analogy than before.
Keep it concise, supportive, and easy to follow."""
    elif score < 80:
        instruction = f"""The student has partial understanding (score: {score}/100).
Missing or unclear area: {misconception or eval_feedback}

Acknowledge what they got right, then clarify the missing part with a simple, concrete example."""
    else:
        instruction = f"""The student gave a strong answer (score: {score}/100).
Praise their understanding and let them know you're going to ask one more quick question
to confirm mastery before moving on."""

    prompt = f"""You are a personalized AI tutor.

Concept: {concept}
Study Material:
{study_context}

Previous Question: {previous_question}
Student's Answer: {student_answer}
Evaluation Summary: {evaluation}
Recent History: {chat_history[-4:]}

{instruction}

RULES:
- Keep your response concise, encouraging, and interactive.
- Do not repeat the same explanation verbatim.
- Do NOT write a new test question inside your feedback (the system asks the next question separately)."""

    text, _ = generate_text(
        prompt=prompt,
        system_instruction="You are an adaptive personal AI tutor.",
    )
    return text


def answer_clarifying_question(
    user_id: str,
    topic_id: Optional[str],
    message: str,
    current_concept: str = "",
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Answer an open-ended clarifying question grounded in topic + shared bulk documents."""
    ctx = build_tutor_context(user_id=user_id, topic_id=topic_id, concept=current_concept)
    has_material = ctx["shared_chunk_count"] > 0 or ctx["topic_source_count"] > 0

    history_lines = []
    for item in (history or [])[-6:]:
        role = item.get("role", "user")
        content = item.get("content") or item.get("tutor_message") or item.get("student_answer") or ""
        if content:
            history_lines.append(f"{role}: {content}")

    prompt = f"""You are the dedicated Agentic Tutor for topic: "{ctx['topic_title']}" (Subject: {ctx['subject_name']}).
{f'Active concept under study: {current_concept}' if current_concept else ''}

Uploaded Study Material (Topic Focus + Shared Bulk Context):
{ctx['study_context']}

Recent Conversation:
{chr(10).join(history_lines) if history_lines else 'None'}

Student Question / Doubt:
{message}

Instructions:
- Answer clearly, interactively, and concisely.
- Ground your answer in the uploaded study material first; cite document names/pages when helpful.
- If a detail goes beyond the uploaded notes, briefly note what is from general knowledge."""

    reply, model_used = generate_text(
        prompt=prompt,
        system_instruction="You are a helpful, grounded LearnSphere AI Topic Tutor.",
    )
    return {
        "reply": reply,
        "from_uploaded_material": has_material,
        "model_used": model_used,
        "topic_id": topic_id,
        "topic_title": ctx["topic_title"],
        "shared_document_count": ctx["shared_document_count"],
        "sources": ctx["topic_sources"],
    }


class TutorState(TypedDict, total=False):
    action: str  # "start" | "answer"
    session_id: str
    student_id: str
    topic_id: str
    topic_name: str

    quiz_results: Dict[str, Any]
    weak_concepts: List[str]
    current_index: int

    current_concept: str
    evaluated_concept: str
    next_concept: Optional[str]
    initial_mistake: Dict[str, Any]

    study_context: str
    shared_document_count: int
    shared_context_characters: int
    topic_sources: List[Dict[str, Any]]
    concept_progress: Dict[str, Dict[str, Any]]
    current_question: Dict[str, str]

    student_answer: str
    evaluation: Dict[str, Any]
    tutor_message: str
    tutor_response: str

    history: List[Dict[str, Any]]
    status: str  # "active" | "completed"
    route_decision: str  # "retry" | "next_concept" | "complete"
    final_report: Optional[Dict[str, Any]]


def route_entry(state: TutorState) -> str:
    """Route graph entry based on whether we are starting or evaluating an answer."""
    if state.get("action") == "answer":
        return "evaluate_answer"
    return "select_concept"


def select_concept_node(state: TutorState) -> Dict[str, Any]:
    """Select the weak concept at current_index and locate its initial failed quiz question."""
    weak = state.get("weak_concepts", [])
    idx = state.get("current_index", 0)

    if not weak or idx >= len(weak):
        return {"current_concept": "", "initial_mistake": {}}

    concept = weak[idx]
    mistake: Dict[str, Any] = {}
    for q in state.get("quiz_results", {}).get("questions", []):
        if q.get("concept") == concept and not q.get("is_correct"):
            mistake = q
            break

    return {
        "current_concept": concept,
        "initial_mistake": mistake,
    }


def retrieve_context_node(state: TutorState) -> Dict[str, Any]:
    """Retrieve topic-specific notes together with shared bulk uploaded study context."""
    ctx = build_tutor_context(
        user_id=state["student_id"],
        topic_id=state.get("topic_id"),
        concept=state.get("current_concept", ""),
    )
    return {
        "study_context": ctx["study_context"],
        "shared_document_count": ctx["shared_document_count"],
        "shared_context_characters": ctx["shared_context_characters"],
        "topic_sources": ctx["topic_sources"],
    }


def teach_node(state: TutorState) -> Dict[str, Any]:
    """Generate the initial teaching explanation for the active concept."""
    concept = state["current_concept"]
    explanation = generate_tutor_response(
        concept=concept,
        initial_mistake=state.get("initial_mistake", {}),
        study_context=state.get("study_context", ""),
        chat_history=state.get("history", []),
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


def generate_question_node(state: TutorState) -> Dict[str, Any]:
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
    history.append(
        {
            "type": "tutor_turn",
            "concept": concept,
            "tutor_message": state.get("tutor_message", ""),
            "question": question_obj["question"],
        }
    )

    return {
        "current_question": question_obj,
        "concept_progress": progress,
        "history": history,
        "status": "active",
    }


def evaluate_answer_node(state: TutorState) -> Dict[str, Any]:
    """Evaluate the student's response against the current question using Gemini."""
    concept = state["current_concept"]
    current_q = state.get("current_question", {})
    evaluation = evaluate_answer(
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


def update_mastery_node(state: TutorState) -> Dict[str, Any]:
    """Update mastery score, attempts, consecutive passes, and concept status."""
    concept = state["evaluated_concept"]
    evaluation = state["evaluation"]

    progress = {k: dict(v) for k, v in state.get("concept_progress", {}).items()}
    updated_concept = update_mastery(progress[concept], evaluation)
    progress[concept] = updated_concept

    history = list(state.get("history", []))
    history.append(
        {
            "type": "student_answer",
            "concept": concept,
            "question": state.get("current_question", {}).get("question", ""),
            "student_answer": state.get("student_answer", ""),
            "evaluation": evaluation,
            "mastery_score": updated_concept["mastery_score"],
            "concept_status": updated_concept["status"],
        }
    )

    return {
        "concept_progress": progress,
        "history": history,
    }


def route_progress_node(state: TutorState) -> Dict[str, Any]:
    """Decide whether to retry current concept, advance to next weak concept, or complete."""
    concept = state["evaluated_concept"]
    concept_data = state["concept_progress"][concept]
    weak = state.get("weak_concepts", [])
    current_index = state.get("current_index", 0)

    if concept_data.get("status") != "mastered":
        return {"route_decision": "retry", "next_concept": None}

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

    return {"route_decision": "complete", "next_concept": None}


def route_after_progress(state: TutorState) -> str:
    return state["route_decision"]


def generate_feedback_node(state: TutorState) -> Dict[str, Any]:
    """Generate adaptive feedback when the student has not yet mastered the concept."""
    concept = state["current_concept"]
    feedback = generate_feedback(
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


def generate_report_node(state: TutorState) -> Dict[str, Any]:
    """Generate the final learning improvement report and mark the session completed."""
    report = generate_report(state)
    topic_label = state.get("topic_name") or state.get("topic_id", "this topic")
    evaluated = state.get("evaluated_concept", "")
    completion_msg = (
        f"Congratulations! You have mastered **{evaluated}** and completed all weak "
        f"concepts in **{topic_label}**."
    )

    history = list(state.get("history", []))
    history.append(
        {
            "type": "session_completed",
            "tutor_message": completion_msg,
            "report": report,
        }
    )

    return {
        "final_report": report,
        "status": "completed",
        "current_question": {},
        "tutor_message": completion_msg,
        "tutor_response": completion_msg,
        "history": history,
    }


def _build_tutor_graph():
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
    return builder.compile()


tutor_graph = _build_tutor_graph()
