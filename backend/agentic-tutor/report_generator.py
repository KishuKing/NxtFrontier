"""Generate structured final improvement reports from actual session mastery data."""


def generate_report(session: dict) -> dict:
    """Build a concept-by-concept improvement report comparing initial quiz accuracy vs tutoring mastery."""
    report = []
    total_attempts = 0

    for concept, data in session.get("concept_progress", {}).items():
        initial_acc = round(float(data.get("initial_accuracy", 0.0)), 2)
        mastery_score = int(data.get("mastery_score", 0))
        attempts = int(data.get("attempts", 0))
        total_attempts += attempts

        report.append({
            "concept": concept,
            "initial_accuracy": initial_acc,
            "mastery_score": mastery_score,
            "improvement": round(mastery_score - initial_acc, 2),
            "attempts": attempts,
            "consecutive_passes": int(data.get("consecutive_passes", 0)),
            "status": data.get("status", "weak"),
        })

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
