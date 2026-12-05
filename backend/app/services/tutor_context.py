"""Retrieve topic-specific notes together with shared bulk study context from Supabase."""

import re
from typing import Any, Dict, List, Optional

from app.core.supabase_client import get_supabase_client

MAX_TOPIC_CONTEXT_CHARS = 6000
MAX_SHARED_CONTEXT_CHARS = 8000
TOKEN_SPLIT_RE = re.compile(r"[A-Za-z0-9_]{3,}")


def _format_chunk_label(chunk: Dict[str, Any], doc_names: Dict[str, str]) -> str:
    doc_name = doc_names.get(chunk.get("document_id", ""), "Uploaded Note")
    parts = [doc_name]
    if chunk.get("source_page") is not None:
        parts.append(f"Page {chunk['source_page']}")
    if chunk.get("source_slide") is not None:
        parts.append(f"Slide {chunk['source_slide']}")
    section = (chunk.get("metadata") or {}).get("section_label")
    if section:
        parts.append(str(section))
    return " • ".join(parts)


def _format_summary_excerpt(summary_row: Optional[Dict[str, Any]]) -> str:
    if not summary_row:
        return ""
    content = summary_row.get("content") or {}
    parts: List[str] = []
    if isinstance(content, dict):
        for field, label in (
            ("topic_overview", "Overview"),
            ("simple_explanation", "Simple Explanation"),
            ("formal_definition", "Formal Definition"),
            ("working_mechanism", "Mechanism"),
        ):
            val = content.get(field)
            if isinstance(val, str) and val.strip():
                parts.append(f"{label}: {val.strip()}")
        for list_field, label in (
            ("important_points", "Important Points"),
            ("key_terminology", "Key Terminology"),
        ):
            items = content.get(list_field)
            if isinstance(items, list) and items:
                parts.append(f"{label}: " + "; ".join(str(x) for x in items[:6]))
    if not parts and summary_row.get("summary_text"):
        parts.append(str(summary_row["summary_text"]).strip())
    return "\n".join(parts)[:2500]


def _score_chunk_relevance(
    chunk: Dict[str, Any],
    keywords: set[str],
    subject_name: str,
) -> tuple[int, int]:
    """Score chunk by keyword overlap and same-subject affinity."""
    text_lower = (chunk.get("content") or "").lower()
    keyword_hits = sum(1 for kw in keywords if kw in text_lower)
    same_subj = 1 if (subject_name and (chunk.get("subject") or "").lower() == subject_name.lower()) else 0
    return (keyword_hits, same_subj)


def build_tutor_context(
    user_id: str,
    topic_id: Optional[str] = None,
    concept: str = "",
) -> Dict[str, Any]:
    """Build combined context: Topic-specific summary/sources + Shared Bulk Document Context."""
    sb = get_supabase_client()

    topic: Optional[Dict[str, Any]] = None
    subject_name = "General"
    module_title = ""
    topic_title = "General Study"
    key_concepts: List[str] = []
    topic_chunks: List[Dict[str, Any]] = []
    topic_sources_meta: List[Dict[str, Any]] = []
    summary_text = ""

    # 1. Load all user documents so every topic tutor shares the full bulk upload awareness
    docs_res = (
        sb.table("documents")
        .select("id, file_name, title, subject, status")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    all_docs = docs_res.data or []
    doc_names = {
        d["id"]: d.get("file_name") or d.get("title") or d["id"]
        for d in all_docs
    }

    # 2. Load topic-specific metadata, summary, and mapped source chunks
    if topic_id:
        topic_res = (
            sb.table("topics")
            .select("*")
            .eq("id", topic_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if topic_res.data:
            topic = topic_res.data[0]
            topic_title = topic.get("title") or topic_title
            key_concepts = list(topic.get("key_concepts") or [])

            if topic.get("subject_id"):
                subj_res = (
                    sb.table("subjects")
                    .select("id, name")
                    .eq("id", topic["subject_id"])
                    .eq("user_id", user_id)
                    .limit(1)
                    .execute()
                )
                if subj_res.data:
                    subject_name = subj_res.data[0].get("name") or subject_name

            if topic.get("module_id"):
                mod_res = (
                    sb.table("modules")
                    .select("id, title")
                    .eq("id", topic["module_id"])
                    .eq("user_id", user_id)
                    .limit(1)
                    .execute()
                )
                if mod_res.data:
                    module_title = mod_res.data[0].get("title") or ""

            summary_res = (
                sb.table("topic_summaries")
                .select("summary_text, content")
                .eq("topic_id", topic_id)
                .eq("user_id", user_id)
                .order("version", desc=True)
                .limit(1)
                .execute()
            )
            summary_text = _format_summary_excerpt(summary_res.data[0] if summary_res.data else None)

            sources_res = (
                sb.table("topic_document_sources")
                .select("document_id, chunk_id, source_page, source_slide")
                .eq("topic_id", topic_id)
                .eq("user_id", user_id)
                .execute()
            )
            raw_sources = sources_res.data or []
            chunk_ids = [s["chunk_id"] for s in raw_sources if s.get("chunk_id")]
            topic_doc_ids = list({s["document_id"] for s in raw_sources if s.get("document_id")})

            seen_src_keys = set()
            for s in raw_sources:
                key = (s.get("document_id"), s.get("source_page"), s.get("source_slide"))
                if key in seen_src_keys:
                    continue
                seen_src_keys.add(key)
                topic_sources_meta.append(
                    {
                        "document_id": s.get("document_id"),
                        "document_name": doc_names.get(s.get("document_id", ""), "Uploaded Note"),
                        "source_page": s.get("source_page"),
                        "source_slide": s.get("source_slide"),
                    }
                )

            if chunk_ids:
                topic_chunks = (
                    sb.table("document_chunks")
                    .select("id, document_id, subject, content, chunk_index, source_page, source_slide, metadata")
                    .eq("user_id", user_id)
                    .in_("id", chunk_ids)
                    .order("chunk_index")
                    .execute()
                    .data
                    or []
                )
            elif topic_doc_ids:
                topic_chunks = (
                    sb.table("document_chunks")
                    .select("id, document_id, subject, content, chunk_index, source_page, source_slide, metadata")
                    .eq("user_id", user_id)
                    .in_("document_id", topic_doc_ids)
                    .order("chunk_index")
                    .limit(10)
                    .execute()
                    .data
                    or []
                )

    # 3. Load shared bulk document chunks across ALL uploaded documents for this user
    all_chunks = (
        sb.table("document_chunks")
        .select("id, document_id, subject, content, chunk_index, source_page, source_slide, metadata")
        .eq("user_id", user_id)
        .order("chunk_index")
        .limit(80)
        .execute()
        .data
        or []
    )

    topic_chunk_ids = {c["id"] for c in topic_chunks}
    keywords = {
        w.lower()
        for w in TOKEN_SPLIT_RE.findall(f"{concept} {topic_title} {' '.join(key_concepts)}")
    }

    # Build Topic-Specific Focus section
    topic_parts: List[str] = []
    if topic:
        header_lines = [f"Subject: {subject_name}"]
        if module_title:
            header_lines.append(f"Module: {module_title}")
        header_lines.append(f"Topic Module: {topic_title}")
        if topic.get("description"):
            header_lines.append(f"Topic Overview: {topic['description']}")
        if key_concepts:
            header_lines.append(f"Key Concepts: {', '.join(key_concepts)}")
        topic_parts.append("\n".join(header_lines))

    if summary_text:
        topic_parts.append(f"Topic Summary:\n{summary_text}")

    topic_chars = sum(len(p) for p in topic_parts)
    for ch in topic_chunks:
        snippet = f"[{_format_chunk_label(ch, doc_names)}]\n{(ch.get('content') or '').strip()}"
        if topic_chars + len(snippet) > MAX_TOPIC_CONTEXT_CHARS and topic_parts:
            break
        topic_parts.append(snippet)
        topic_chars += len(snippet)

    # Build Shared Bulk Document Context (ensuring broad coverage across uploaded files)
    remaining_chunks = [c for c in all_chunks if c["id"] not in topic_chunk_ids]
    remaining_chunks.sort(
        key=lambda ch: _score_chunk_relevance(ch, keywords, subject_name),
        reverse=True,
    )

    # Guarantee at least one chunk per uploaded document before filling with highest-ranked chunks
    selected_shared: List[Dict[str, Any]] = []
    seen_shared_ids: set[str] = set()
    docs_covered: set[str] = {c["document_id"] for c in topic_chunks if c.get("document_id")}
    for ch in remaining_chunks:
        doc_id = ch.get("document_id")
        if doc_id and doc_id not in docs_covered:
            selected_shared.append(ch)
            seen_shared_ids.add(ch["id"])
            docs_covered.add(doc_id)
    for ch in remaining_chunks:
        if ch["id"] not in seen_shared_ids:
            selected_shared.append(ch)
            seen_shared_ids.add(ch["id"])

    shared_parts: List[str] = []
    shared_chars = 0
    for ch in selected_shared:
        snippet = f"[{_format_chunk_label(ch, doc_names)}]\n{(ch.get('content') or '').strip()}"
        if shared_chars + len(snippet) > MAX_SHARED_CONTEXT_CHARS and shared_parts:
            break
        shared_parts.append(snippet)
        shared_chars += len(snippet)

    # If all chunks were already topic-mapped, still expose them as shared bulk context summary
    if not shared_parts and all_chunks:
        for ch in all_chunks[:4]:
            snippet = f"[{_format_chunk_label(ch, doc_names)}]\n{(ch.get('content') or '').strip()}"
            if shared_chars + len(snippet) > MAX_SHARED_CONTEXT_CHARS and shared_parts:
                break
            shared_parts.append(snippet)
            shared_chars += len(snippet)

    focus_label = f"Concept Focus ({concept})" if concept else f"Topic Focus ({topic_title})"
    topic_block = "\n\n".join(topic_parts) if topic_parts else "No topic-specific excerpts available."
    shared_block = "\n\n".join(shared_parts) if shared_parts else "No bulk uploaded document chunks available yet."

    study_context = (
        f"{focus_label}:\n{topic_block}\n\n"
        f"Shared Bulk Document Context (Across All Uploaded Study Material):\n{shared_block}"
    )

    return {
        "topic_id": topic_id,
        "topic_title": topic_title,
        "subject_name": subject_name,
        "module_title": module_title,
        "key_concepts": key_concepts,
        "study_context": study_context,
        "topic_source_count": len(topic_sources_meta),
        "shared_document_count": len(all_docs),
        "shared_chunk_count": len(all_chunks),
        "shared_context_characters": len(study_context),
        "shared_documents": [
            {
                "id": d["id"],
                "file_name": d.get("file_name") or d.get("title") or d["id"],
                "subject": d.get("subject") or "General",
            }
            for d in all_docs
        ],
        "topic_sources": topic_sources_meta,
    }
