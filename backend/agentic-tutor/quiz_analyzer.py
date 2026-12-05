"""Analyze initial quiz results to identify and rank weak concepts."""


def analyze_quiz(quiz_results: dict, mastery_threshold: float = 70.0) -> dict:
    """Analyze quiz questions by concept and return weak concepts sorted lowest accuracy first."""
    concept_scores: dict[str, dict] = {}

    for question in quiz_results.get("questions", []):
        concept = question["concept"]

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
            concept_scores[concept]["failed_questions"].append({
                "question": question.get("question", ""),
                "student_answer": question.get("student_answer", ""),
                "correct_answer": question.get("correct_answer", ""),
            })

    weak_concepts = []
    concept_breakdown = {}

    for concept, data in concept_scores.items():
        total = data["total"]
        accuracy = round((data["correct"] / total) * 100, 2) if total else 0.0

        concept_breakdown[concept] = {
            "total": total,
            "correct": data["correct"],
            "accuracy": accuracy,
        }

        if accuracy < mastery_threshold:
            weak_concepts.append({
                "concept": concept,
                "accuracy": accuracy,
                "status": "weak",
                "failed_questions": data["failed_questions"],
            })

    weak_concepts.sort(key=lambda x: x["accuracy"])

    return {
        "weak_concepts": weak_concepts,
        "total_weak_concepts": len(weak_concepts),
        "concept_breakdown": concept_breakdown,
    }
