"""Server-side quiz generation, secure grading, and adaptive learning engine."""

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from pydantic import BaseModel, Field

from app.core.gemini_client import generate_structured_json
from app.core.supabase_client import get_supabase_client


class GeneratedQuestionAI(BaseModel):
    """Single generated assessment question."""

    question: str
    type: str = Field(default="mcq", description="mcq, true_false, or application")
    options: List[str] = Field(default_factory=list)
    correct_answer: str
    explanation: str
    concept_tag: str = Field(default="Core Concept")


class QuizGenerationAI(BaseModel):
    """Structured list of generated questions."""

    questions: List[GeneratedQuestionAI] = Field(default_factory=list)


class AdaptiveRecommendationItemAI(BaseModel):
    """Single adaptive next-step recommendation."""

    action_type: str = Field(
        default="practice_quiz",
        description="review_explanation, practice_quiz, flashcards, diagram_practice, or prerequisite",
    )
    title: str
    reason: str
    priority: int = 1


class AdaptiveAnalysisAI(BaseModel):
    """Structured output from analyze_performance_and_recommend()."""

    weak_prerequisites: List[str] = Field(default_factory=list)
    recurring_mistake_pattern: str = ""
    recommended_difficulty: str = "medium"
    recommendations: List[AdaptiveRecommendationItemAI] = Field(default_factory=list)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_uuid(val: str, name: str) -> str:
    try:
        return str(UUID(val))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid UUID for {name}: '{val}'",
        ) from exc


def _resolve_assessment_context(
    sb: Any,
    user_id: str,
    mode: str,
    subject_id: Optional[str],
    module_id: Optional[str],
    topic_id: Optional[str],
) -> Dict[str, Any]:
    """Resolve user-owned subject/module/topic and retrieve ONLY topic-specific chunks."""
    if mode == "topic":
        if not topic_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="topic_id is required for topic-wise tests.",
            )
        tid = _validate_uuid(topic_id, "topic_id")
        topic_res = (
            sb.table("topics").select("*").eq("id", tid).eq("user_id", user_id).limit(1).execute()
        )
        if not topic_res.data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Topic not found or access denied.",
            )
        topic = topic_res.data[0]
        sid = topic["subject_id"]
        mid = topic.get("module_id")

        subj_res = sb.table("subjects").select("id, name").eq("id", sid).eq("user_id", user_id).limit(1).execute()
        subject_name = subj_res.data[0]["name"] if subj_res.data else "General"

        # Retrieve ONLY chunks mapped to this topic
        sources = (
            sb.table("topic_document_sources")
            .select("chunk_id, document_id")
            .eq("topic_id", tid)
            .eq("user_id", user_id)
            .execute()
            .data
            or []
        )
        chunk_ids = [s["chunk_id"] for s in sources if s.get("chunk_id")]
        doc_ids = list({s["document_id"] for s in sources if s.get("document_id")})

        chunks: List[Dict[str, Any]] = []
        if chunk_ids:
            chunks = (
                sb.table("document_chunks")
                .select("id, content, topic_id")
                .eq("user_id", user_id)
                .in_("id", chunk_ids)
                .limit(12)
                .execute()
                .data
                or []
            )
        if not chunks and doc_ids:
            chunks = (
                sb.table("document_chunks")
                .select("id, content, topic_id")
                .eq("user_id", user_id)
                .in_("document_id", doc_ids)
                .limit(10)
                .execute()
                .data
                or []
            )

        context_parts = [c["content"] for c in chunks if c.get("content")]
        if not context_parts:
            summary_res = (
                sb.table("topic_summaries")
                .select("summary_text")
                .eq("topic_id", tid)
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
            if summary_res.data and summary_res.data[0].get("summary_text"):
                context_parts.append(summary_res.data[0]["summary_text"])

        if not context_parts:
            context_parts.append(f"Topic: {topic['title']}. {topic.get('description') or ''}")

        return {
            "mode": "topic",
            "subject_id": sid,
            "module_id": mid,
            "topic_id": tid,
            "subject_name": subject_name,
            "topic_title": topic["title"],
            "document_id": doc_ids[0] if doc_ids else None,
            "context_text": "\n\n---\n\n".join(context_parts),
        }

    # Module exam mode
    if not module_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="module_id is required for full module exams.",
        )
    mid = _validate_uuid(module_id, "module_id")
    mod_res = sb.table("modules").select("*").eq("id", mid).eq("user_id", user_id).limit(1).execute()
    if not mod_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Module not found or access denied.",
        )
    mod = mod_res.data[0]
    sid = subject_id or mod["subject_id"]
    subj_res = sb.table("subjects").select("id, name").eq("id", sid).eq("user_id", user_id).limit(1).execute()
    subject_name = subj_res.data[0]["name"] if subj_res.data else "General"

    mod_topics = (
        sb.table("topics")
        .select("id, title, description")
        .eq("module_id", mid)
        .eq("user_id", user_id)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    topic_ids = [t["id"] for t in mod_topics]
    sources = (
        sb.table("topic_document_sources")
        .select("chunk_id, document_id")
        .eq("user_id", user_id)
        .in_("topic_id", topic_ids)
        .execute()
        .data
        or []
    ) if topic_ids else []

    chunk_ids = list({s["chunk_id"] for s in sources if s.get("chunk_id")})
    doc_ids = list({s["document_id"] for s in sources if s.get("document_id")})
    chunks = (
        sb.table("document_chunks")
        .select("id, content")
        .eq("user_id", user_id)
        .in_("id", chunk_ids[:16])
        .execute()
        .data
        or []
    ) if chunk_ids else []

    context_parts = [c["content"] for c in chunks if c.get("content")]
    if not context_parts:
        context_parts = [f"{t['title']}: {t.get('description') or ''}" for t in mod_topics]
    if not context_parts:
        context_parts = [f"Module: {mod['title']}"]

    return {
        "mode": "module",
        "subject_id": sid,
        "module_id": mid,
        "topic_id": topic_ids[0] if len(topic_ids) == 1 else None,
        "subject_name": subject_name,
        "topic_title": mod["title"],
        "document_id": doc_ids[0] if doc_ids else None,
        "context_text": "\n\n---\n\n".join(context_parts),
    }


def generate_quiz(
    context_text: str,
    subject: str,
    topic: str,
    difficulty: str = "medium",
    count: int = 5,
    question_types: Optional[List[str]] = None,
) -> List[GeneratedQuestionAI]:
    """Ported & hardened quiz generator using resilient Gemini structured output."""
    types_str = ", ".join(question_types or ["mcq", "true_false", "application"])
    prompt = f"""Generate {count} {difficulty}-difficulty quiz questions for Subject: "{subject}", Topic: "{topic}".
Question types to include: {types_str}.
IMPORTANT: Focus strictly on the actual subject concepts, definitions, mechanisms, and problem-solving.
NEVER ask meta-questions about syllabus structure, module numbers, chapter numbers, or page numbers.
For "true_false", options MUST be ["True", "False"]. For "mcq" or "application", provide 4 clear options.
`correct_answer` MUST exactly match one of the strings in `options`.
Provide a concise `concept_tag` (the specific sub-concept tested) and a clear `explanation`.

Study Material:
\"\"\"
{context_text[:14000]}
\"\"\""""

    parsed, _ = generate_structured_json(
        prompt=prompt,
        response_schema=QuizGenerationAI,
        system_instruction="You are an expert academic assessment author. Return accurate, unambiguous questions.",
    )
    return parsed.questions


def analyze_performance_and_recommend(
    subject: str,
    topic: str,
    recent_responses: List[Dict[str, Any]],
    current_mastery: float,
) -> Dict[str, Any]:
    """Ported Adaptive AI Learning Engine: detect knowledge gaps and next best actions."""
    prompt = f"""Analyze this student's recent quiz responses for Subject: "{subject}", Topic: "{topic}".
Current Mastery Score: {current_mastery:.1f}%

Recent Responses:
{recent_responses[:15]}

Identify 1-3 weak_prerequisites, recurring_mistake_pattern, recommended_difficulty ("easy"|"medium"|"hard"), and 2 actionable recommendations."""

    parsed, _ = generate_structured_json(
        prompt=prompt,
        response_schema=AdaptiveAnalysisAI,
        system_instruction="You are an Adaptive AI Learning Engine providing targeted revision guidance.",
    )
    return parsed.model_dump()


def generate_quiz_session(
    user_id: str,
    mode: str = "topic",
    subject_id: Optional[str] = None,
    module_id: Optional[str] = None,
    topic_id: Optional[str] = None,
    difficulty: Optional[str] = None,
    count: int = 5,
    question_types: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Generate a quiz session, store answer keys securely on backend, and return sanitized questions."""
    sb = get_supabase_client()
    ctx = _resolve_assessment_context(sb, user_id, mode, subject_id, module_id, topic_id)

    chosen_difficulty = difficulty or "medium"
    if not difficulty:
        mastery_resp = (
            sb.table("topic_mastery")
            .select("recommended_difficulty")
            .eq("user_id", user_id)
            .eq("subject", ctx["subject_name"])
            .eq("topic", ctx["topic_title"])
            .limit(1)
            .execute()
        )
        if mastery_resp.data:
            chosen_difficulty = mastery_resp.data[0].get("recommended_difficulty") or "medium"

    generated = generate_quiz(
        context_text=ctx["context_text"],
        subject=ctx["subject_name"],
        topic=ctx["topic_title"],
        difficulty=chosen_difficulty,
        count=max(1, min(15, count)),
        question_types=question_types,
    )
    if not generated:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI could not generate questions from the selected material.",
        )

    session_row = (
        sb.table("quiz_sessions")
        .insert(
            {
                "user_id": user_id,
                "mode": ctx["mode"],
                "subject_id": ctx["subject_id"],
                "module_id": ctx["module_id"],
                "topic_id": ctx["topic_id"],
                "subject_name": ctx["subject_name"],
                "topic_title": ctx["topic_title"],
                "difficulty": chosen_difficulty,
                "status": "in_progress",
            }
        )
        .execute()
        .data[0]
    )
    session_id = session_row["id"]

    q_rows = [
        {
            "session_id": session_id,
            "user_id": user_id,
            "question_index": idx,
            "question_text": q.question,
            "question_type": q.type,
            "options": q.options,
            "correct_answer": q.correct_answer,
            "explanation": q.explanation,
            "concept_tag": q.concept_tag or ctx["topic_title"],
            "topic_id": ctx["topic_id"],
        }
        for idx, q in enumerate(generated)
    ]
    inserted_qs = sb.table("quiz_session_questions").insert(q_rows).execute().data or []

    # Strip correct_answer & explanation before returning to client
    sanitized_questions = [
        {
            "id": q["id"],
            "question_index": q["question_index"],
            "type": q["question_type"],
            "question": q["question_text"],
            "options": q["options"],
            "concept_tag": q["concept_tag"],
        }
        for q in sorted(inserted_qs, key=lambda item: item["question_index"])
    ]

    return {
        "session_id": session_id,
        "mode": ctx["mode"],
        "subject_id": ctx["subject_id"],
        "module_id": ctx["module_id"],
        "topic_id": ctx["topic_id"],
        "subject_name": ctx["subject_name"],
        "topic_title": ctx["topic_title"],
        "difficulty": chosen_difficulty,
        "questions": sanitized_questions,
    }


def _award_xp_and_streak(sb: Any, user_id: str, xp_delta: int, minutes_delta: int) -> None:
    prof_resp = sb.table("profiles").select("*").eq("id", user_id).limit(1).execute()
    if not prof_resp.data:
        return
    profile = prof_resp.data[0]

    new_xp = (profile.get("xp") or 0) + xp_delta
    new_level = max(1, (new_xp // 250) + 1)
    today_str = date.today().isoformat()
    last_active = profile.get("last_active_date")
    streak = profile.get("streak_days") or 0
    today_mins = profile.get("today_minutes") or 0

    if last_active != today_str:
        yesterday_str = (date.today() - timedelta(days=1)).isoformat()
        streak = (streak + 1) if last_active == yesterday_str else 1
        today_mins = minutes_delta
    else:
        streak = max(1, streak)
        today_mins += minutes_delta

    sb.table("profiles").update(
        {
            "xp": new_xp,
            "level": new_level,
            "streak_days": streak,
            "last_active_date": today_str,
            "today_minutes": today_mins,
            "updated_at": _now_iso(),
        }
    ).eq("id", user_id).execute()


def submit_quiz_session(
    user_id: str,
    session_id: str,
    answers: List[Dict[str, Any]],
    time_spent_seconds: int = 0,
) -> Dict[str, Any]:
    """Grade quiz answers strictly on the backend and persist results + adaptive insights."""
    sb = get_supabase_client()
    sid = _validate_uuid(session_id, "session_id")

    sess_res = (
        sb.table("quiz_sessions").select("*").eq("id", sid).eq("user_id", user_id).limit(1).execute()
    )
    if not sess_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz session not found or access denied.",
        )
    session = sess_res.data[0]

    # Idempotency: return existing attempt if already submitted
    if session["status"] == "submitted":
        existing_attempt = (
            sb.table("quiz_attempts")
            .select("id")
            .eq("session_id", sid)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if existing_attempt.data:
            return get_assessment_result(existing_attempt.data[0]["id"], user_id)

    stored_qs = (
        sb.table("quiz_session_questions")
        .select("*")
        .eq("session_id", sid)
        .eq("user_id", user_id)
        .order("question_index")
        .execute()
        .data
        or []
    )
    if not stored_qs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session questions missing.")

    ans_by_qid = {str(a["question_id"]): a for a in answers}

    graded_items: List[Dict[str, Any]] = []
    correct_count = 0
    concept_stats: Dict[str, Dict[str, int]] = {}

    for q in stored_qs:
        qid = q["id"]
        submitted = ans_by_qid.get(qid, {})
        user_ans = str(submitted.get("selected_answer") or "").strip()
        correct_ans = str(q["correct_answer"]).strip()
        is_correct = bool(user_ans) and user_ans.casefold() == correct_ans.casefold()
        if is_correct:
            correct_count += 1

        concept = q.get("concept_tag") or session["topic_title"]
        c_entry = concept_stats.setdefault(concept, {"total": 0, "correct": 0})
        c_entry["total"] += 1
        if is_correct:
            c_entry["correct"] += 1

        graded_items.append(
            {
                "question_id": qid,
                "question_text": q["question_text"],
                "question_type": q["question_type"],
                "user_answer": user_ans or "(Unanswered)",
                "correct_answer": correct_ans,
                "is_correct": is_correct,
                "explanation": q.get("explanation") or "",
                "concept_tag": concept,
                "response_time_ms": int(submitted.get("response_time_ms") or 0),
                "topic_id": q.get("topic_id"),
            }
        )

    total_questions = len(stored_qs)
    score_pct = round((correct_count / max(1, total_questions)) * 100)
    xp_earned = correct_count * 20 + (15 if total_questions > 0 and correct_count == total_questions else 5)

    attempt_row = (
        sb.table("quiz_attempts")
        .insert(
            {
                "user_id": user_id,
                "session_id": sid,
                "subject_id": session.get("subject_id"),
                "module_id": session.get("module_id"),
                "topic_id": session.get("topic_id"),
                "subject": session["subject_name"],
                "topic": session["topic_title"],
                "difficulty": session["difficulty"],
                "score": score_pct,
                "total_questions": total_questions,
                "xp_earned": xp_earned,
                "time_spent_seconds": max(0, time_spent_seconds),
            }
        )
        .execute()
        .data[0]
    )
    attempt_id = attempt_row["id"]

    resp_rows = [
        {
            "attempt_id": attempt_id,
            "user_id": user_id,
            "session_question_id": item["question_id"],
            "topic_id": item["topic_id"],
            "concept_tag": item["concept_tag"],
            "subject": session["subject_name"],
            "topic": item["concept_tag"],
            "question_text": item["question_text"],
            "question_type": item["question_type"],
            "user_answer": item["user_answer"],
            "correct_answer": item["correct_answer"],
            "is_correct": item["is_correct"],
            "response_time_ms": item["response_time_ms"],
            "explanation": item["explanation"],
        }
        for item in graded_items
    ]
    if resp_rows:
        sb.table("question_responses").insert(resp_rows).execute()

    # Update topic_mastery (preserving history, never duplicating)
    existing_mastery = (
        sb.table("topic_mastery")
        .select("*")
        .eq("user_id", user_id)
        .eq("subject", session["subject_name"])
        .eq("topic", session["topic_title"])
        .limit(1)
        .execute()
    )
    if existing_mastery.data:
        prev = existing_mastery.data[0]
        new_attempts = int(prev.get("attempts_count") or 0) + total_questions
        new_correct = int(prev.get("correct_count") or 0) + correct_count
        mastery_score = round((new_correct / max(1, new_attempts)) * 100, 1)
    else:
        new_attempts = total_questions
        new_correct = correct_count
        mastery_score = round((correct_count / max(1, total_questions)) * 100, 1)

    # Do not mark mastered solely from one small quiz unless score >= 80 & >= 5 attempts
    mastery_status = (
        "mastered"
        if (mastery_score >= 80 and new_attempts >= 5)
        else ("learning" if mastery_score >= 50 else "weak")
    )

    try:
        ai_insights = analyze_performance_and_recommend(
            session["subject_name"],
            session["topic_title"],
            [
                {
                    "concept": g["concept_tag"],
                    "is_correct": g["is_correct"],
                    "user_answer": g["user_answer"],
                    "correct_answer": g["correct_answer"],
                }
                for g in graded_items
            ],
            mastery_score,
        )
    except Exception:
        ai_insights = {
            "weak_prerequisites": [],
            "recurring_mistake_pattern": "Review the explanations for missed questions below.",
            "recommended_difficulty": (
                "easy" if mastery_score < 50 else ("medium" if mastery_score < 80 else "hard")
            ),
            "recommendations": [],
        }

    sb.table("topic_mastery").upsert(
        {
            "user_id": user_id,
            "subject_id": session.get("subject_id"),
            "topic_id": session.get("topic_id"),
            "subject": session["subject_name"],
            "topic": session["topic_title"],
            "mastery_score": mastery_score,
            "attempts_count": new_attempts,
            "correct_count": new_correct,
            "status": mastery_status,
            "weak_prerequisites": ai_insights.get("weak_prerequisites", []),
            "recommended_difficulty": ai_insights.get("recommended_difficulty", "medium"),
            "last_practiced_at": _now_iso(),
        },
        on_conflict="user_id,subject,topic",
    ).execute()

    for rec in ai_insights.get("recommendations", []):
        sb.table("learning_recommendations").insert(
            {
                "user_id": user_id,
                "subject": session["subject_name"],
                "topic": session["topic_title"],
                "action_type": rec.get("action_type", "practice_quiz"),
                "title": rec.get("title", f"Practice {session['topic_title']}"),
                "reason": rec.get("reason", "Targeted revision based on your quiz performance."),
                "priority": int(rec.get("priority") or 1),
            }
        ).execute()

    _award_xp_and_streak(sb, user_id, xp_delta=xp_earned, minutes_delta=max(1, time_spent_seconds // 60))

    sb.table("quiz_sessions").update(
        {"status": "submitted", "submitted_at": _now_iso()}
    ).eq("id", sid).eq("user_id", user_id).execute()

    concept_breakdown = []
    strong_concepts = []
    weak_concepts = []
    for c_name, stats in concept_stats.items():
        acc = round((stats["correct"] / max(1, stats["total"])) * 100, 1)
        c_status = "strong" if acc >= 70 else "weak"
        concept_breakdown.append(
            {
                "concept": c_name,
                "correct": stats["correct"],
                "total": stats["total"],
                "accuracy": acc,
                "status": c_status,
            }
        )
        if c_status == "strong":
            strong_concepts.append(c_name)
        else:
            weak_concepts.append(c_name)

    return {
        "attempt_id": attempt_id,
        "session_id": sid,
        "subject_id": session.get("subject_id"),
        "module_id": session.get("module_id"),
        "topic_id": session.get("topic_id"),
        "subject_name": session["subject_name"],
        "topic_title": session["topic_title"],
        "score_percent": score_pct,
        "correct_count": correct_count,
        "total_questions": total_questions,
        "xp_earned": xp_earned,
        "mastery_score": mastery_score,
        "mastery_status": mastery_status,
        "recommended_difficulty": ai_insights.get("recommended_difficulty", "medium"),
        "strong_concepts": strong_concepts,
        "weak_concepts": weak_concepts,
        "concept_breakdown": concept_breakdown,
        "ai_insights": ai_insights,
        "questions": graded_items,
    }


def get_assessment_result(attempt_id: str, user_id: str) -> Dict[str, Any]:
    """Retrieve a previously graded assessment attempt and its question responses."""
    sb = get_supabase_client()
    aid = _validate_uuid(attempt_id, "attempt_id")
    att_res = (
        sb.table("quiz_attempts").select("*").eq("id", aid).eq("user_id", user_id).limit(1).execute()
    )
    if not att_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment attempt not found.")
    attempt = att_res.data[0]

    responses = (
        sb.table("question_responses")
        .select("*")
        .eq("attempt_id", aid)
        .eq("user_id", user_id)
        .order("created_at")
        .execute()
        .data
        or []
    )
    correct_count = sum(1 for r in responses if r.get("is_correct"))
    total_questions = len(responses) or int(attempt.get("total_questions") or 0)

    concept_stats: Dict[str, Dict[str, int]] = {}
    for r in responses:
        c = r.get("concept_tag") or r.get("topic") or attempt["topic"]
        entry = concept_stats.setdefault(c, {"total": 0, "correct": 0})
        entry["total"] += 1
        if r.get("is_correct"):
            entry["correct"] += 1

    concept_breakdown = []
    strong_concepts = []
    weak_concepts = []
    for c_name, stats in concept_stats.items():
        acc = round((stats["correct"] / max(1, stats["total"])) * 100, 1)
        c_status = "strong" if acc >= 70 else "weak"
        concept_breakdown.append(
            {
                "concept": c_name,
                "correct": stats["correct"],
                "total": stats["total"],
                "accuracy": acc,
                "status": c_status,
            }
        )
        if c_status == "strong":
            strong_concepts.append(c_name)
        else:
            weak_concepts.append(c_name)

    return {
        "attempt_id": aid,
        "session_id": attempt.get("session_id"),
        "subject_id": attempt.get("subject_id"),
        "module_id": attempt.get("module_id"),
        "topic_id": attempt.get("topic_id"),
        "subject_name": attempt["subject"],
        "topic_title": attempt["topic"],
        "score_percent": attempt["score"],
        "correct_count": correct_count,
        "total_questions": total_questions,
        "xp_earned": attempt.get("xp_earned") or 0,
        "strong_concepts": strong_concepts,
        "weak_concepts": weak_concepts,
        "concept_breakdown": concept_breakdown,
        "questions": [
            {
                "question_id": r.get("session_question_id") or r["id"],
                "question_text": r["question_text"],
                "question_type": r["question_type"],
                "user_answer": r["user_answer"],
                "correct_answer": r["correct_answer"],
                "is_correct": r["is_correct"],
                "explanation": r.get("explanation") or "",
                "concept_tag": r.get("concept_tag") or r.get("topic"),
            }
            for r in responses
        ],
    }


def get_adaptive_insights(user_id: str) -> Dict[str, Any]:
    """Return user's topic_mastery records and learning_recommendations."""
    sb = get_supabase_client()
    mastery = (
        sb.table("topic_mastery")
        .select("*")
        .eq("user_id", user_id)
        .order("last_practiced_at", desc=True)
        .execute()
        .data
        or []
    )
    recommendations = (
        sb.table("learning_recommendations")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(10)
        .execute()
        .data
        or []
    )
    return {"mastery": mastery, "recommendations": recommendations}
