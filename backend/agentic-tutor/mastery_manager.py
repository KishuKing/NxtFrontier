"""Python-controlled mastery calculation and progression rules."""

MASTERY_PASS_SCORE = 80
PRACTICE_PASS_SCORE = 60
REQUIRED_CONSECUTIVE_PASSES = 2


def init_concept_progress(concept: str, initial_accuracy: float = 0.0) -> dict:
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


def update_mastery(concept_data: dict, evaluation: dict) -> dict:
    """Update concept mastery metrics deterministically from an evaluation result."""
    updated = dict(concept_data)
    score = max(0, min(100, int(evaluation.get("understanding_score", 0))))
    attempts = updated.get("attempts", 0) + 1
    prev_mastery = updated.get("mastery_score", 0)

    updated["attempts"] = attempts
    updated["latest_score"] = score
    updated["last_misconception"] = str(evaluation.get("misconception") or "").strip()

    if score >= MASTERY_PASS_SCORE and evaluation.get("is_correct", True):
        updated["consecutive_passes"] = updated.get("consecutive_passes", 0) + 1
    else:
        updated["consecutive_passes"] = 0

    updated["mastery_score"] = round(
        (prev_mastery * (attempts - 1) + score) / attempts
    )

    if updated["consecutive_passes"] >= REQUIRED_CONSECUTIVE_PASSES:
        updated["status"] = "mastered"
    elif score >= PRACTICE_PASS_SCORE:
        updated["status"] = "practicing"
    else:
        updated["status"] = "weak"

    return updated
