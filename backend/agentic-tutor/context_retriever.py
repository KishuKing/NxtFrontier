"""Retrieve concept-specific notes together with shared bulk study context."""

from dummy_data import bulk_study_notes, topic_knowledge, topics


def retrieve_context(concept: str, topic_id: str | None = None) -> str:
    """Return concept notes paired with shared context from the bulk uploaded material."""
    concept_notes = topic_knowledge.get(concept)

    if not concept_notes:
        lower_target = concept.strip().lower()
        for key, value in topic_knowledge.items():
            if key.lower() == lower_target or lower_target in key.lower():
                concept_notes = value
                break

    if not concept_notes:
        concept_notes = "No dedicated concept note found; refer to shared bulk study material."

    topic_info = topics.get(topic_id, {}) if topic_id else {}
    topic_header = (
        f"Topic Module: {topic_info.get('topic_name', topic_id)}\n"
        f"Topic Summary: {topic_info.get('summary', '')}\n"
        if topic_info
        else ""
    )

    return (
        f"{topic_header}"
        f"Concept Focus ({concept}):\n{concept_notes.strip()}\n\n"
        f"Shared Bulk Document Context:\n{bulk_study_notes.strip()}"
    )
