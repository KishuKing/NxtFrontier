"""Evaluate a student's answer using structured JSON output from Gemini."""

import json
import re
from tutor_agent import MODEL, client


def _parse_json_response(raw_text: str) -> dict:
    """Parse JSON safely, stripping optional markdown fences."""
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def evaluate_answer(
    concept: str,
    question: str,
    correct_answer: str,
    student_answer: str,
    study_context: str = "",
) -> dict:
    """Evaluate the student's answer and return structured score, correctness, misconception, and feedback."""
    if not student_answer or not student_answer.strip():
        return {
            "is_correct": False,
            "understanding_score": 0,
            "misconception": "No answer was provided.",
            "feedback": "Please share your answer so we can work through the concept together.",
        }

    context_block = f"\nStudy Material:\n{study_context}\n" if study_context else ""

    prompt = f"""
    You are an educational answer evaluator.

    Concept: {concept}
    Question: {question}
    Expected Answer: {correct_answer}
    Student Answer: {student_answer}
    {context_block}
    Evaluate the student's understanding.

    Return ONLY valid JSON:
    {{
        "is_correct": true,
        "understanding_score": 80,
        "misconception": "",
        "feedback": "Good explanation!"
    }}

    Rules:
    - understanding_score must be an integer between 0 and 100.
    - Accept answers with equivalent meaning; do not require exact wording.
    - Identify conceptual misunderstandings clearly in "misconception" (empty string if none).
    - Set is_correct to true when understanding_score >= 70, and false otherwise.
    """

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config={"response_mime_type": "application/json"},
    )

    data = _parse_json_response(response.text)
    raw_score = data.get("understanding_score", 0)
    try:
        score = max(0, min(100, int(round(float(raw_score)))))
    except (TypeError, ValueError):
        score = 0

    is_correct = bool(data.get("is_correct", score >= 70))
    misconception = str(data.get("misconception") or "").strip()
    feedback = str(data.get("feedback") or "").strip() or (
        "Good understanding!" if is_correct else "Let's review this concept again."
    )

    return {
        "is_correct": is_correct,
        "understanding_score": score,
        "misconception": misconception,
        "feedback": feedback,
    }
