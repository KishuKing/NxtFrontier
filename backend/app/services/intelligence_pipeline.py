"""Multi-document Gemini analysis & on-demand topic learning theory generation."""

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from postgrest.exceptions import APIError

from app.core.gemini_client import generate_structured_json
from app.core.supabase_client import get_supabase_client
from app.models.schemas import (
    LearningHierarchyAI,
    TopicLearningContentAI,
)

HIERARCHY_SYSTEM_INSTRUCTION = """You are an expert curriculum architect.
You will receive extracted text chunks from multiple uploaded study documents.
Each chunk includes its exact document_id, document_name, and page or slide number.

Classification Rules:
1. Analyze the actual extracted content across ALL documents collectively—not just filenames.
2. Identify overarching academic/domain Subject(s). Do NOT force unrelated subjects into one subject.
3. Preserve module numbering and structure when present in the notes; if no module structure exists, group related topics logically.
4. Identify canonical Topics, subtopics, and key_concepts. Do NOT invent unsupported topics.
5. Detect overlapping information across documents and MERGE them into a single canonical Topic while preserving ALL contributing `sources` (`document_id`, `document_name`, `page_numbers`, `slide_numbers`, `relevance_note`). Never invent document IDs or page/slide numbers."""

TOPIC_THEORY_SYSTEM_INSTRUCTION = """You are an expert university educator writing a complete, self-contained learning page for a single topic, grounded strictly in the provided topic-specific source excerpts.

Requirements:
- Cover: topic_overview, simple_explanation, formal_definition, types_and_classifications, working_mechanism, step_by_step_explanation, examples, real_world_applications, advantages, limitations, important_points, key_terminology.
- Preserve technical terminology without oversimplifying core concepts, and avoid repeating the same explanation across sections.
- Set diagram_description ONLY if a diagram/figure is actually described in the provided source text; otherwise null.
- Never invent facts or claim a source contains information it does not. If you add brief helpful context beyond the uploaded notes, place it strictly in `general_ai_notes`."""

MAX_CHARS_PER_AI_BATCH = 12000
WHITESPACE_RE = re.compile(r"\s+")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_name(name: str) -> str:
    """Trim and collapse internal whitespace for consistent matching."""
    return WHITESPACE_RE.sub(" ", name.strip())


def _is_unique_violation(exc: Exception) -> bool:
    if isinstance(exc, APIError):
        return getattr(exc, "code", None) == "23505" or "23505" in str(exc) or "duplicate key" in str(exc).lower()
    return "23505" in str(exc) or "duplicate key" in str(exc).lower()


def _compute_fingerprint(document_ids: List[str]) -> str:
    joined = "|".join(sorted(document_ids))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]


def _update_job(
    job_id: str,
    status: str,
    stage: str,
    progress: int,
    error_message: Optional[str] = None,
    completed: bool = False,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    sb = get_supabase_client()
    payload: Dict[str, Any] = {
        "status": status,
        "stage": stage,
        "progress": progress,
        "updated_at": _now_iso(),
    }
    if error_message is not None:
        payload["error_message"] = error_message
    if completed:
        payload["completed_at"] = _now_iso()
    if metadata is not None:
        payload["metadata"] = metadata
    sb.table("processing_jobs").update(payload).eq("id", job_id).execute()


def find_active_job(user_id: str, document_ids: List[str]) -> Optional[Dict[str, Any]]:
    """Return an existing queued/processing job for the same user and document set, if any."""
    sb = get_supabase_client()
    res = (
        sb.table("processing_jobs")
        .select("*")
        .eq("user_id", user_id)
        .in_("status", ["queued", "processing"])
        .order("created_at", desc=True)
        .limit(5)
        .execute()
    )
    target_fp = _compute_fingerprint(document_ids)
    target_set = set(document_ids)
    for job in res.data or []:
        meta = job.get("metadata") or {}
        if meta.get("fingerprint") == target_fp or set(meta.get("document_ids") or []) == target_set:
            return job
    return None


def create_processing_job(user_id: str, document_ids: List[str]) -> Dict[str, Any]:
    """Create a new processing_jobs record in queued state."""
    sb = get_supabase_client()
    res = (
        sb.table("processing_jobs")
        .insert(
            {
                "user_id": user_id,
                "status": "queued",
                "stage": "upload",
                "progress": 0,
                "metadata": {
                    "document_ids": document_ids,
                    "fingerprint": _compute_fingerprint(document_ids),
                },
                "started_at": _now_iso(),
            }
        )
        .execute()
    )
    if not res.data:
        raise RuntimeError("Failed to create processing job in Supabase.")
    return res.data[0]


def _build_chunk_batches(
    documents: List[Dict[str, Any]],
    chunks: List[Dict[str, Any]],
    max_chars_per_batch: int = MAX_CHARS_PER_AI_BATCH,
) -> List[str]:
    """Group document chunks into token-aware prompt batches."""
    doc_map = {d["id"]: d for d in documents}
    entries: List[str] = []

    if chunks:
        for ch in chunks:
            doc = doc_map.get(ch["document_id"], {})
            doc_name = doc.get("file_name") or doc.get("title") or ch["document_id"]
            ref_parts = [f"document_id={ch['document_id']}", f"document_name={doc_name}"]
            if ch.get("source_page") is not None:
                ref_parts.append(f"page={ch['source_page']}")
            if ch.get("source_slide") is not None:
                ref_parts.append(f"slide={ch['source_slide']}")
            section = (ch.get("metadata") or {}).get("section_label")
            if section:
                ref_parts.append(f"section={section}")
            entries.append(f"[{', '.join(ref_parts)}]\n{ch['content']}\n")
    else:
        for doc_id, doc in doc_map.items():
            if doc.get("raw_text"):
                doc_name = doc.get("file_name") or doc.get("title") or doc_id
                entries.append(f"[document_id={doc_id}, document_name={doc_name}]\n{doc['raw_text']}\n")

    batches: List[str] = []
    current_parts: List[str] = []
    current_len = 0
    header = (
        "Analyze these study document chunks and organize them into Subjects -> Modules -> Topics "
        "(with subtopics, key_concepts, and exact source citations):\n\n"
    )

    for entry in entries:
        if current_parts and current_len + len(entry) > max_chars_per_batch:
            batches.append(header + "\n".join(current_parts))
            current_parts = [entry]
            current_len = len(entry)
        else:
            current_parts.append(entry)
            current_len += len(entry)

    if current_parts:
        batches.append(header + "\n".join(current_parts))

    return batches


def _discover_hierarchy_in_batches(
    documents: List[Dict[str, Any]],
    chunks: List[Dict[str, Any]],
) -> tuple[LearningHierarchyAI, str]:
    """Identify Subject -> Module -> Topic hierarchy across bounded batches."""
    batches = _build_chunk_batches(documents, chunks)
    if not batches:
        raise ValueError("No extracted text chunks available for Gemini analysis.")

    if len(batches) == 1:
        return generate_structured_json(
            prompt=batches[0],
            response_schema=LearningHierarchyAI,
            system_instruction=HIERARCHY_SYSTEM_INSTRUCTION,
        )

    partial_hierarchies: List[LearningHierarchyAI] = []
    for batch_prompt in batches:
        partial, _ = generate_structured_json(
            prompt=batch_prompt,
            response_schema=LearningHierarchyAI,
            system_instruction=HIERARCHY_SYSTEM_INSTRUCTION,
        )
        partial_hierarchies.append(partial)

    merge_prompt = (
        "Merge these partial Subject -> Module -> Topic hierarchies from different chunk batches "
        "into ONE unified, deduplicated hierarchy. Merge overlapping topics, avoid duplicate "
        "subjects/modules/topics, and preserve all document_id, page_numbers, and slide_numbers:\n\n"
        + "\n---\n".join(ph.model_dump_json() for ph in partial_hierarchies)
    )
    return generate_structured_json(
        prompt=merge_prompt,
        response_schema=LearningHierarchyAI,
        system_instruction=HIERARCHY_SYSTEM_INSTRUCTION,
    )


def _find_matching_chunk(
    chunks: List[Dict[str, Any]],
    document_id: str,
    page_num: Optional[int],
    slide_num: Optional[int],
) -> Optional[Dict[str, Any]]:
    for ch in chunks:
        if ch["document_id"] != document_id:
            continue
        if page_num is not None and ch.get("source_page") == page_num:
            return ch
        if slide_num is not None and ch.get("source_slide") == slide_num:
            return ch
    for ch in chunks:
        if ch["document_id"] == document_id:
            return ch
    return None


def _find_subject(sb: Any, user_id: str, clean_name: str) -> Optional[str]:
    rows = (
        sb.table("subjects")
        .select("id, name")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    target = clean_name.casefold()
    for r in rows:
        if _normalize_name(r["name"]).casefold() == target:
            return r["id"]
    return None


def _get_or_create_subject(sb: Any, user_id: str, name: str, description: str, sort_order: int) -> str:
    """User-scoped, race-safe Subject resolution using upsert & 23505 recovery."""
    clean_name = _normalize_name(name)
    existing_id = _find_subject(sb, user_id, clean_name)
    if existing_id:
        return existing_id

    try:
        res = (
            sb.table("subjects")
            .upsert(
                {
                    "user_id": user_id,
                    "name": clean_name,
                    "description": description,
                    "status": "ready",
                    "sort_order": sort_order,
                },
                on_conflict="user_id,name",
            )
            .execute()
        )
        if res.data:
            return res.data[0]["id"]
    except Exception as exc:
        if not _is_unique_violation(exc):
            raise

    recovered = _find_subject(sb, user_id, clean_name)
    if recovered:
        return recovered
    raise RuntimeError(f"Failed to resolve subject '{clean_name}' for user '{user_id}'.")


def _find_module(sb: Any, user_id: str, subject_id: str, clean_title: str) -> Optional[str]:
    rows = (
        sb.table("modules")
        .select("id, title")
        .eq("user_id", user_id)
        .eq("subject_id", subject_id)
        .execute()
        .data
        or []
    )
    target = clean_title.casefold()
    for r in rows:
        if _normalize_name(r["title"]).casefold() == target:
            return r["id"]
    return None


def _get_or_create_module(
    sb: Any,
    user_id: str,
    subject_id: str,
    title: str,
    description: str,
    sort_order: int,
) -> str:
    """User- and subject-scoped, race-safe Module resolution."""
    clean_title = _normalize_name(title)
    existing_id = _find_module(sb, user_id, subject_id, clean_title)
    if existing_id:
        return existing_id

    try:
        res = (
            sb.table("modules")
            .insert(
                {
                    "user_id": user_id,
                    "subject_id": subject_id,
                    "title": clean_title,
                    "description": description,
                    "sort_order": sort_order,
                    "source_type": "ai_detected",
                }
            )
            .execute()
        )
        if res.data:
            return res.data[0]["id"]
    except Exception as exc:
        if not _is_unique_violation(exc):
            raise

    recovered = _find_module(sb, user_id, subject_id, clean_title)
    if recovered:
        return recovered
    raise RuntimeError(f"Failed to resolve module '{clean_title}' for subject '{subject_id}'.")


def _find_topic(
    sb: Any,
    user_id: str,
    subject_id: str,
    module_id: str,
    clean_title: str,
) -> Optional[str]:
    rows = (
        sb.table("topics")
        .select("id, title, module_id")
        .eq("user_id", user_id)
        .eq("subject_id", subject_id)
        .eq("module_id", module_id)
        .execute()
        .data
        or []
    )
    target = clean_title.casefold()
    for r in rows:
        if _normalize_name(r["title"]).casefold() == target:
            return r["id"]
    return None


def _get_or_create_topic(
    sb: Any,
    user_id: str,
    subject_id: str,
    module_id: str,
    title: str,
    description: str,
    sort_order: int,
    difficulty: str,
    key_concepts: List[str],
    subtopics: List[str],
) -> str:
    """User-, subject-, and module-scoped, race-safe Topic resolution."""
    clean_title = _normalize_name(title)
    existing_id = _find_topic(sb, user_id, subject_id, module_id, clean_title)
    if existing_id:
        return existing_id

    try:
        res = (
            sb.table("topics")
            .insert(
                {
                    "user_id": user_id,
                    "subject_id": subject_id,
                    "module_id": module_id,
                    "title": clean_title,
                    "description": description[:240],
                    "sort_order": sort_order,
                    "difficulty": difficulty,
                    "key_concepts": key_concepts,
                    "prerequisites": subtopics,
                }
            )
            .execute()
        )
        if res.data:
            return res.data[0]["id"]
    except Exception as exc:
        if not _is_unique_violation(exc):
            raise

    recovered = _find_topic(sb, user_id, subject_id, module_id, clean_title)
    if recovered:
        return recovered
    raise RuntimeError(f"Failed to resolve topic '{clean_title}' for module '{module_id}'.")


def _friendly_error_message(exc: Exception) -> str:
    msg = str(exc)
    lower = msg.lower()
    if "503" in lower or "unavailable" in lower or "high demand" in lower:
        return (
            "The AI model is temporarily experiencing high demand (503). "
            "Your uploaded files and extracted chunks are preserved—please click Retry Analysis."
        )
    if "429" in lower or "rate limit" in lower or "quota" in lower:
        return (
            "Gemini API rate limit reached (429). "
            "Your extracted chunks are preserved—please wait a moment and click Retry Analysis."
        )
    if "401" in lower or "403" in lower or "api key" in lower:
        return "Gemini API authentication failed. Please verify GEMINI_API_KEY on the backend."
    return msg


def run_intelligence_pipeline(job_id: str, user_id: str, document_ids: List[str]) -> Dict[str, Any]:
    """Analyze uploaded documents collectively and generate Subject -> Module -> Topic cards."""
    sb = get_supabase_client()
    last_progress = 15

    try:
        _update_job(job_id, status="processing", stage="loading_documents", progress=last_progress)

        job_row = (
            sb.table("processing_jobs")
            .select("metadata")
            .eq("id", job_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
            .data
        )
        job_meta: Dict[str, Any] = (job_row[0].get("metadata") or {}) if job_row else {}

        docs_res = (
            sb.table("documents")
            .select("*")
            .eq("user_id", user_id)
            .in_("id", document_ids)
            .execute()
        )
        documents = docs_res.data or []
        if not documents:
            raise ValueError("No matching documents found for the provided user_id and document_ids.")

        chunks_res = (
            sb.table("document_chunks")
            .select("*")
            .eq("user_id", user_id)
            .in_("document_id", document_ids)
            .order("chunk_index")
            .execute()
        )
        chunks = chunks_res.data or []

        sb.table("documents").update(
            {"processing_job_id": job_id, "status": "processing"}
        ).in_("id", document_ids).eq("user_id", user_id).execute()

        # Resume from cached Gemini hierarchy if persistence previously failed
        cached_hierarchy = job_meta.get("cached_hierarchy")
        if cached_hierarchy:
            hierarchy = LearningHierarchyAI.model_validate(cached_hierarchy)
            model_used = job_meta.get("model_used") or "cached"
        else:
            last_progress = 40
            _update_job(job_id, status="processing", stage="analyzing_documents", progress=last_progress)
            hierarchy, model_used = _discover_hierarchy_in_batches(documents, chunks)
            job_meta = {
                **job_meta,
                "document_ids": document_ids,
                "fingerprint": _compute_fingerprint(document_ids),
                "model_used": model_used,
                "cached_hierarchy": hierarchy.model_dump(),
            }
            _update_job(
                job_id,
                status="processing",
                stage="creating_topic_cards",
                progress=70,
                metadata=job_meta,
            )

        last_progress = 75
        _update_job(job_id, status="processing", stage="creating_topic_cards", progress=last_progress)
        valid_doc_ids = {d["id"] for d in documents}
        created_subject_ids: List[str] = []
        created_module_ids: List[str] = []
        created_topic_ids: List[str] = []

        for subj_idx, subj in enumerate(hierarchy.subjects, start=1):
            subject_id = _get_or_create_subject(
                sb, user_id, subj.subject_title, subj.description, subj_idx
            )
            created_subject_ids.append(subject_id)

            for mod_idx, mod in enumerate(subj.modules, start=1):
                module_id = _get_or_create_module(
                    sb,
                    user_id,
                    subject_id,
                    mod.module_title,
                    mod.description,
                    mod.order_index or mod_idx,
                )
                created_module_ids.append(module_id)

                for topic_idx, topic in enumerate(mod.topics, start=1):
                    diff = (
                        topic.difficulty
                        if topic.difficulty in ("easy", "medium", "hard")
                        else "medium"
                    )
                    topic_id = _get_or_create_topic(
                        sb=sb,
                        user_id=user_id,
                        subject_id=subject_id,
                        module_id=module_id,
                        title=topic.topic_title,
                        description=topic.short_description,
                        sort_order=topic_idx,
                        difficulty=diff,
                        key_concepts=topic.key_concepts,
                        subtopics=topic.subtopics,
                    )
                    created_topic_ids.append(topic_id)

                    source_rows: List[Dict[str, Any]] = []
                    for src in topic.sources:
                        if src.document_id not in valid_doc_ids:
                            continue
                        if src.page_numbers:
                            for pg in src.page_numbers:
                                matched = _find_matching_chunk(chunks, src.document_id, pg, None)
                                source_rows.append(
                                    {
                                        "user_id": user_id,
                                        "topic_id": topic_id,
                                        "document_id": src.document_id,
                                        "chunk_id": matched["id"] if matched else None,
                                        "source_page": pg,
                                        "source_slide": None,
                                        "excerpt": (
                                            matched["content"][:300]
                                            if matched
                                            else src.relevance_note
                                        ),
                                        "relevance": 1.0,
                                    }
                                )
                        elif src.slide_numbers:
                            for sl in src.slide_numbers:
                                matched = _find_matching_chunk(chunks, src.document_id, None, sl)
                                source_rows.append(
                                    {
                                        "user_id": user_id,
                                        "topic_id": topic_id,
                                        "document_id": src.document_id,
                                        "chunk_id": matched["id"] if matched else None,
                                        "source_page": None,
                                        "source_slide": sl,
                                        "excerpt": (
                                            matched["content"][:300]
                                            if matched
                                            else src.relevance_note
                                        ),
                                        "relevance": 1.0,
                                    }
                                )
                        else:
                            matched = _find_matching_chunk(chunks, src.document_id, None, None)
                            source_rows.append(
                                {
                                    "user_id": user_id,
                                    "topic_id": topic_id,
                                    "document_id": src.document_id,
                                    "chunk_id": matched["id"] if matched else None,
                                    "source_page": None,
                                    "source_slide": None,
                                    "excerpt": src.relevance_note,
                                    "relevance": 1.0,
                                }
                            )

                    if source_rows:
                        existing_srcs = (
                            sb.table("topic_document_sources")
                            .select("document_id, source_page, source_slide")
                            .eq("topic_id", topic_id)
                            .eq("user_id", user_id)
                            .execute()
                            .data
                            or []
                        )
                        seen_keys = {
                            (s["document_id"], s.get("source_page"), s.get("source_slide"))
                            for s in existing_srcs
                        }
                        new_rows = [
                            r
                            for r in source_rows
                            if (r["document_id"], r.get("source_page"), r.get("source_slide"))
                            not in seen_keys
                        ]
                        if new_rows:
                            sb.table("topic_document_sources").insert(new_rows).execute()

        primary_subject = (
            _normalize_name(hierarchy.subjects[0].subject_title)
            if hierarchy.subjects
            else "General"
        )
        sb.table("documents").update(
            {"status": "ready", "subject": primary_subject}
        ).in_("id", document_ids).eq("user_id", user_id).execute()

        _update_job(job_id, status="completed", stage="completed", progress=100, completed=True)

        return {
            "job_id": job_id,
            "status": "completed",
            "model_used": model_used,
            "subjects_created": len(created_subject_ids),
            "modules_created": len(created_module_ids),
            "topics_created": len(created_topic_ids),
        }

    except Exception as exc:
        friendly_err = _friendly_error_message(exc)
        _update_job(
            job_id,
            status="failed",
            stage="failed",
            progress=last_progress,
            error_message=friendly_err,
            completed=True,
        )
        sb.table("documents").update({"status": "failed"}).in_("id", document_ids).eq(
            "user_id", user_id
        ).execute()
        raise


def get_or_generate_topic_learning_content(
    topic_id: str,
    user_id: str,
    force_regenerate: bool = False,
) -> Dict[str, Any]:
    """Return cached topic_summaries content or generate it on-demand via Gemini and persist."""
    sb = get_supabase_client()

    topic_res = (
        sb.table("topics").select("*").eq("id", topic_id).eq("user_id", user_id).limit(1).execute()
    )
    if not topic_res.data:
        raise ValueError("Topic not found for authenticated user.")
    topic = topic_res.data[0]

    existing_res = (
        sb.table("topic_summaries")
        .select("*")
        .eq("topic_id", topic_id)
        .eq("user_id", user_id)
        .order("version", desc=True)
        .limit(1)
        .execute()
    )
    existing_summary = existing_res.data[0] if existing_res.data else None

    if existing_summary and not force_regenerate:
        return existing_summary

    subj_res = (
        sb.table("subjects")
        .select("id, name")
        .eq("id", topic["subject_id"])
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    mod_res = (
        sb.table("modules")
        .select("id, title")
        .eq("id", topic["module_id"])
        .eq("user_id", user_id)
        .limit(1)
        .execute()
        if topic.get("module_id")
        else None
    )

    subject_name = subj_res.data[0]["name"] if subj_res.data else "General"
    module_title = mod_res.data[0]["title"] if (mod_res and mod_res.data) else "Core Module"

    sources_res = (
        sb.table("topic_document_sources")
        .select("*")
        .eq("topic_id", topic_id)
        .eq("user_id", user_id)
        .execute()
    )
    sources = sources_res.data or []
    chunk_ids = [s["chunk_id"] for s in sources if s.get("chunk_id")]
    doc_ids = list({s["document_id"] for s in sources if s.get("document_id")})

    chunks: List[Dict[str, Any]] = []
    if chunk_ids:
        chunks = (
            sb.table("document_chunks")
            .select("*")
            .eq("user_id", user_id)
            .in_("id", chunk_ids)
            .order("chunk_index")
            .execute()
            .data
            or []
        )
    if not chunks and doc_ids:
        chunks = (
            sb.table("document_chunks")
            .select("*")
            .eq("user_id", user_id)
            .in_("document_id", doc_ids)
            .order("chunk_index")
            .limit(12)
            .execute()
            .data
            or []
        )
    if not chunks:
        chunks = (
            sb.table("document_chunks")
            .select("*")
            .eq("user_id", user_id)
            .order("chunk_index")
            .limit(10)
            .execute()
            .data
            or []
        )

    context_snippets: List[str] = []
    total_chars = 0
    for ch in chunks:
        ref = []
        if ch.get("source_page") is not None:
            ref.append(f"page={ch['source_page']}")
        if ch.get("source_slide") is not None:
            ref.append(f"slide={ch['source_slide']}")
        snippet = f"[{' '.join(ref) or 'source'}]\n{ch['content']}"
        if total_chars + len(snippet) > 10000:
            break
        context_snippets.append(snippet)
        total_chars += len(snippet)

    subtopics = topic.get("prerequisites") or []
    key_concepts = topic.get("key_concepts") or []
    prompt = (
        f"Subject: {subject_name}\n"
        f"Module: {module_title}\n"
        f"Topic: {topic['title']}\n"
        f"Description: {topic.get('description') or ''}\n"
        f"Subtopics: {', '.join(subtopics) if subtopics else 'None'}\n"
        f"Key Concepts: {', '.join(key_concepts) if key_concepts else 'None'}\n\n"
        f"Topic-Specific Source Material:\n" + "\n\n---\n\n".join(context_snippets)
    )

    generated, model_used = generate_structured_json(
        prompt=prompt,
        response_schema=TopicLearningContentAI,
        system_instruction=TOPIC_THEORY_SYSTEM_INSTRUCTION,
    )

    content_payload = {
        "topic_overview": generated.topic_overview,
        "simple_explanation": generated.simple_explanation,
        "formal_definition": generated.formal_definition,
        "types_and_classifications": generated.types_and_classifications,
        "working_mechanism": generated.working_mechanism,
        "step_by_step_explanation": generated.step_by_step_explanation,
        "examples": generated.examples,
        "real_world_applications": generated.real_world_applications,
        "advantages": generated.advantages,
        "limitations": generated.limitations,
        "important_points": generated.important_points,
        "key_terminology": generated.key_terminology,
        "diagram_description": generated.diagram_description,
        "general_ai_notes": generated.general_ai_notes,
        "subtopics": subtopics,
        "key_concepts": key_concepts,
    }

    if existing_summary:
        next_version = int(existing_summary.get("version") or 1) + 1
        saved_res = (
            sb.table("topic_summaries")
            .update(
                {
                    "summary_text": generated.simple_explanation,
                    "content": content_payload,
                    "generation_model": model_used,
                    "version": next_version,
                    "updated_at": _now_iso(),
                }
            )
            .eq("id", existing_summary["id"])
            .eq("user_id", user_id)
            .execute()
        )
        return saved_res.data[0]

    saved_res = (
        sb.table("topic_summaries")
        .insert(
            {
                "user_id": user_id,
                "subject_id": topic["subject_id"],
                "module_id": topic.get("module_id"),
                "topic_id": topic_id,
                "title": topic["title"],
                "summary_text": generated.simple_explanation,
                "content": content_payload,
                "generation_model": model_used,
                "version": 1,
                "status": "published",
            }
        )
        .execute()
    )
    return saved_res.data[0]
