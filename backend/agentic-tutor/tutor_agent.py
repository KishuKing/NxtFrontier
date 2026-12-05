"""Gemini-powered tutor teaching and adaptive feedback generation."""

import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def _extract_text(response) -> str:
    """Safely extract trimmed text from a Gemini response."""
    text = getattr(response, "text", None)
    return text.strip() if isinstance(text, str) else ""


def generate_tutor_response(
    concept: str,
    initial_mistake: dict,
    study_context: str,
    chat_history: list | None = None,
    student_message: str = "",
) -> str:
    """Generate the initial teaching explanation (or follow-up teaching) for a weak concept."""
    chat_history = chat_history or []

    if student_message:
        interaction = f"""
        The student responded:
        {student_message}

        Address their response clearly and concisely using the study material.
        """
    elif initial_mistake:
        interaction = f"""
        Begin teaching this concept immediately.

        The student previously missed this initial quiz question:
        - Question: {initial_mistake.get('question', 'N/A')}
        - Student's answer: {initial_mistake.get('student_answer', 'N/A')}
        - Correct answer: {initial_mistake.get('correct_answer', 'N/A')}

        Gently point out the likely misconception and explain the concept clearly
        using simple language and a concrete example or analogy.
        """
    else:
        interaction = """
        Begin teaching this concept clearly from the ground up using simple
        language and a concrete example or analogy.
        """

    prompt = f"""
    You are a personalized Agentic Learning Tutor.

    CURRENT CONCEPT:
    {concept}

    RELEVANT STUDY MATERIAL:
    {study_context}

    PREVIOUS CONVERSATION:
    {chat_history}

    CURRENT TASK:
    {interaction}

    TEACHING RULES:
    1. Teach only this single concept clearly.
    2. Use simple, diploma-friendly language with a practical analogy or example.
    3. Stay faithful to the uploaded study material.
    4. Do NOT ask a test question yourself (the system will present a separate verification question next).
    5. End with a short encouraging transition like "Let's check your understanding with a quick question."
    """

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
    )
    return _extract_text(response)


def generate_feedback(
    concept: str,
    evaluation: dict,
    study_context: str,
    previous_question: str = "",
    student_answer: str = "",
    chat_history: list | None = None,
) -> str:
    """Generate adaptive feedback based on the evaluator's structured score and misconception."""
    score = evaluation.get("understanding_score", 0)
    misconception = evaluation.get("misconception", "")
    eval_feedback = evaluation.get("feedback", "")
    chat_history = chat_history or []

    if score < 60:
        instruction = f"""
        The student has not understood the concept yet (score: {score}/100).
        Misconception: {misconception or 'Unclear or incomplete understanding.'}

        Explain the concept again using a COMPLETELY DIFFERENT example or analogy
        than before. Keep it concise and easy to follow.
        """
    elif score < 80:
        instruction = f"""
        The student has partial understanding (score: {score}/100).
        Missing or unclear area: {misconception or eval_feedback}

        Acknowledge what they got right, then clarify the missing part with a
        simple, concrete example.
        """
    else:
        instruction = f"""
        The student gave a strong answer (score: {score}/100).
        Praise their understanding and let them know you're going to ask one
        more quick question to confirm mastery before moving on.
        """

    prompt = f"""
    You are a personalized AI tutor.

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
    - Do NOT write a new test question inside your feedback (the system asks the next question separately).
    """

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
    )
    return _extract_text(response)
