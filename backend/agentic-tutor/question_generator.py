"""Generate conceptual test questions grounded in study material."""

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


def generate_test_question(
    concept: str,
    study_context: str,
    previous_questions: list[str] | None = None,
) -> dict:
    """Generate one conceptual question and expected answer, avoiding previously asked questions."""
    previous_questions = previous_questions or []
    avoid_block = ""
    if previous_questions:
        formatted = "\n".join(f"- {q}" for q in previous_questions[-5:])
        avoid_block = f"""
    Already Asked Questions (DO NOT repeat or trivially rephrase these):
    {formatted}
    """

    prompt = f"""
    Generate ONE conceptual question to test a student's understanding.

    Concept: {concept}

    Study Material:
    {study_context}
    {avoid_block}
    Return ONLY valid JSON:
    {{
        "question": "Your question",
        "correct_answer": "Expected answer"
    }}

    Rules:
    - Test conceptual understanding, not simple memorization.
    - Keep it appropriate for a diploma/undergraduate student.
    - Base it strictly on the provided study material.
    - Ask a fresh question different from any already asked questions.
    """

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config={"response_mime_type": "application/json"},
    )

    data = _parse_json_response(response.text)
    question = str(data.get("question") or "").strip()
    correct_answer = str(data.get("correct_answer") or "").strip()

    if not question:
        question = f"In your own words, how does {concept} work and why is it important?"
    if not correct_answer:
        correct_answer = f"A clear explanation of {concept} consistent with the study material."

    return {
        "question": question,
        "correct_answer": correct_answer,
    }
