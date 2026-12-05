"""My Learning routes: Subject -> Module -> Topic Cards -> On-Demand Topic Learning Page."""

from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Body, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.auth import resolve_user_id
from app.core.supabase_client import get_supabase_client
from app.services.intelligence_pipeline import get_or_generate_topic_learning_content

router = APIRouter(tags=["My Learning"])

_subtopic_progress_store: Dict[tuple[str, str], List[str]] = {}


class SubtopicProgressRequest(BaseModel):
    user_id: Optional[UUID] = None
    completed_subtopics: List[str] = Field(default_factory=list)


def _enrich_sources(sb: Any, sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    doc_ids = list({src["document_id"] for src in sources if src.get("document_id")})
    doc_names: Dict[str, str] = {}
    if doc_ids:
        docs = (
            sb.table("documents")
            .select("id, file_name, title")
            .in_("id", doc_ids)
            .execute()
            .data
            or []
        )
        doc_names = {d["id"]: d.get("file_name") or d.get("title") or d["id"] for d in docs}
    return [
        {**src, "document_name": doc_names.get(src["document_id"], src["document_id"])}
        for src in sources
    ]


@router.get("/api/learning-space")
@router.get("/api/subjects")
def get_learning_subjects(
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Return all Subject Cards with module and topic counts for My Learning."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()

    subjects = (
        sb.table("subjects")
        .select("*")
        .eq("user_id", uid)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    if not subjects:
        return {"subjects": []}

    subject_ids = [s["id"] for s in subjects]
    modules = (
        sb.table("modules")
        .select("id, subject_id, title, description, sort_order")
        .eq("user_id", uid)
        .in_("subject_id", subject_ids)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    topics = (
        sb.table("topics")
        .select("id, subject_id, module_id, title, difficulty")
        .eq("user_id", uid)
        .in_("subject_id", subject_ids)
        .order("sort_order")
        .execute()
        .data
        or []
    )

    mods_by_subj: Dict[str, List[Dict[str, Any]]] = {}
    for m in modules:
        mods_by_subj.setdefault(m["subject_id"], []).append(m)

    topics_by_subj: Dict[str, List[Dict[str, Any]]] = {}
    for t in topics:
        topics_by_subj.setdefault(t["subject_id"], []).append(t)

    result = [
        {
            **s,
            "module_count": len(mods_by_subj.get(s["id"], [])),
            "topic_count": len(topics_by_subj.get(s["id"], [])),
            "topic_ids": [t["id"] for t in topics_by_subj.get(s["id"], [])],
        }
        for s in subjects
    ]
    return {"subjects": result}


@router.get("/api/learning-space/subjects/{subject_id}")
@router.get("/api/subjects/{subject_id}/modules")
def get_subject_modules(
    subject_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Return a Subject, its Module Cards, and any direct topics without modules."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    sid = str(subject_id)

    subj_res = sb.table("subjects").select("*").eq("id", sid).eq("user_id", uid).limit(1).execute()
    if not subj_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    modules = (
        sb.table("modules")
        .select("*")
        .eq("subject_id", sid)
        .eq("user_id", uid)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    topics = (
        sb.table("topics")
        .select("*")
        .eq("subject_id", sid)
        .eq("user_id", uid)
        .order("sort_order")
        .execute()
        .data
        or []
    )

    topics_by_mod: Dict[str, List[Dict[str, Any]]] = {}
    direct_topics: List[Dict[str, Any]] = []
    for t in topics:
        if t.get("module_id"):
            topics_by_mod.setdefault(t["module_id"], []).append(t)
        else:
            direct_topics.append(t)

    enriched_modules = [
        {
            **m,
            "topic_count": len(topics_by_mod.get(m["id"], [])),
            "topic_ids": [t["id"] for t in topics_by_mod.get(m["id"], [])],
        }
        for m in modules
    ]

    return {
        "subject": subj_res.data[0],
        "modules": enriched_modules,
        "direct_topics": direct_topics,
    }


@router.get("/api/learning-space/modules/{module_id}")
@router.get("/api/modules/{module_id}/topics")
def get_module_topics(
    module_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Return a Module, its parent Subject, and its Topic Cards."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    mid = str(module_id)

    mod_res = sb.table("modules").select("*").eq("id", mid).eq("user_id", uid).limit(1).execute()
    if not mod_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found.")

    module = mod_res.data[0]
    subj_res = (
        sb.table("subjects")
        .select("*")
        .eq("id", module["subject_id"])
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    topics = (
        sb.table("topics")
        .select("*")
        .eq("module_id", mid)
        .eq("user_id", uid)
        .order("sort_order")
        .execute()
        .data
        or []
    )

    topic_ids = [t["id"] for t in topics]
    source_counts: Dict[str, int] = {}
    if topic_ids:
        srcs = (
            sb.table("topic_document_sources")
            .select("topic_id")
            .eq("user_id", uid)
            .in_("topic_id", topic_ids)
            .execute()
            .data
            or []
        )
        for s in srcs:
            source_counts[s["topic_id"]] = source_counts.get(s["topic_id"], 0) + 1

    enriched_topics = [{**t, "source_count": source_counts.get(t["id"], 0)} for t in topics]

    return {
        "subject": subj_res.data[0] if subj_res.data else None,
        "module": module,
        "topics": enriched_topics,
    }


def _load_topic_page_response(
    topic_id: UUID,
    uid: str,
    force_regenerate: bool = False,
) -> Dict[str, Any]:
    sb = get_supabase_client()
    tid = str(topic_id)

    topic_res = sb.table("topics").select("*").eq("id", tid).eq("user_id", uid).limit(1).execute()
    if not topic_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")

    topic = topic_res.data[0]
    subj_res = (
        sb.table("subjects")
        .select("id, name")
        .eq("id", topic["subject_id"])
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    mod_res = (
        sb.table("modules")
        .select("id, title")
        .eq("id", topic["module_id"])
        .eq("user_id", uid)
        .limit(1)
        .execute()
        if topic.get("module_id")
        else None
    )

    # Cache-first on-demand Gemini theory generation
    summary = get_or_generate_topic_learning_content(
        topic_id=tid,
        user_id=uid,
        force_regenerate=force_regenerate,
    )

    sources_res = (
        sb.table("topic_document_sources")
        .select("*")
        .eq("topic_id", tid)
        .eq("user_id", uid)
        .execute()
    )

    prev_topic_id: Optional[str] = None
    next_topic_id: Optional[str] = None
    if topic.get("module_id"):
        siblings = (
            sb.table("topics")
            .select("id")
            .eq("module_id", topic["module_id"])
            .eq("user_id", uid)
            .order("sort_order")
            .execute()
            .data
            or []
        )
        sib_ids = [s["id"] for s in siblings]
        if tid in sib_ids:
            idx = sib_ids.index(tid)
            if idx > 0:
                prev_topic_id = sib_ids[idx - 1]
            if idx < len(sib_ids) - 1:
                next_topic_id = sib_ids[idx + 1]

    subj_name = subj_res.data[0]["name"] if subj_res.data else "General"
    tm_res = (
        sb.table("topic_mastery")
        .select("status")
        .eq("user_id", uid)
        .eq("subject", subj_name)
        .eq("topic", topic["title"])
        .limit(1)
        .execute()
    )
    is_completed = bool(
        tm_res.data and tm_res.data[0].get("status") in ("completed", "mastered")
    )

    return {
        "subject": subj_res.data[0] if subj_res.data else None,
        "module": mod_res.data[0] if (mod_res and mod_res.data) else None,
        "topic": topic,
        "summary": summary,
        "sources": _enrich_sources(sb, sources_res.data or []),
        "prev_topic_id": prev_topic_id,
        "next_topic_id": next_topic_id,
        "completed": is_completed,
    }


@router.get("/api/learning-space/topics/{topic_id}")
@router.get("/api/topics/{topic_id}")
@router.get("/api/topics/{topic_id}/learning-content")
def get_topic_learning_page(
    topic_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Fetch topic learning content (auto-generating and caching on first visit)."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    return _load_topic_page_response(topic_id, uid, force_regenerate=False)


@router.post("/api/topics/{topic_id}/generate-learning-content")
def regenerate_topic_learning_page(
    topic_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Generate or retry learning content generation for a topic."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    return _load_topic_page_response(topic_id, uid, force_regenerate=True)


@router.post("/api/topics/{topic_id}/complete")
def mark_topic_complete(
    topic_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Mark a topic as completed in topic_mastery."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    tid = str(topic_id)

    topic_res = (
        sb.table("topics")
        .select("id, title, subject_id")
        .eq("id", tid)
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not topic_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")

    topic = topic_res.data[0]
    subj_res = (
        sb.table("subjects").select("name").eq("id", topic["subject_id"]).limit(1).execute()
    )
    subject_name = subj_res.data[0]["name"] if subj_res.data else "General"

    existing = (
        sb.table("topic_mastery")
        .select("id, mastery_score")
        .eq("user_id", uid)
        .eq("subject", subject_name)
        .eq("topic", topic["title"])
        .limit(1)
        .execute()
    )
    if existing.data:
        row_id = existing.data[0]["id"]
        score = max(float(existing.data[0].get("mastery_score") or 0), 70.0)
        sb.table("topic_mastery").update(
            {"status": "mastered", "mastery_score": score}
        ).eq("id", row_id).execute()
    else:
        sb.table("topic_mastery").insert(
            {
                "user_id": uid,
                "subject": subject_name,
                "topic": topic["title"],
                "mastery_score": 70.0,
                "attempts_count": 1,
                "correct_count": 1,
                "status": "mastered",
                "recommended_difficulty": "medium",
            }
        ).execute()

    return {"topic_id": tid, "status": "mastered"}


def _compute_subtopic_payload(
    subtopics: List[str],
    completed_list: List[str],
) -> Dict[str, Any]:
    completed_set = {s.strip() for s in completed_list if s and s.strip()}
    items = [
        {"title": st, "completed": st in completed_set}
        for st in subtopics
    ]
    total = len(subtopics)
    done = sum(1 for item in items if item["completed"])
    pct = round((done / total) * 100) if total > 0 else 0
    return {
        "subtopics": items,
        "completed_subtopics": [item["title"] for item in items if item["completed"]],
        "completed_count": done,
        "total_count": total,
        "progress_percent": pct,
    }


@router.get("/api/topics/{topic_id}/subtopics/progress")
def get_subtopic_progress(
    topic_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Return per-subtopic completion checklist and percentage for a topic."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    tid = str(topic_id)

    topic_res = (
        sb.table("topics")
        .select("id, prerequisites, key_concepts")
        .eq("id", tid)
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not topic_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    t = topic_res.data[0]
    subtopics = list(t.get("prerequisites") or t.get("key_concepts") or [])
    completed = _subtopic_progress_store.get((uid, tid), [])
    return {"topic_id": tid, **_compute_subtopic_payload(subtopics, completed)}


@router.post("/api/topics/{topic_id}/subtopics/progress")
def update_subtopic_progress(
    topic_id: UUID,
    payload: SubtopicProgressRequest = Body(...),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Update per-subtopic completion checklist and sync progress to topic_mastery."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    sb = get_supabase_client()
    tid = str(topic_id)

    topic_res = (
        sb.table("topics")
        .select("id, title, subject_id, prerequisites, key_concepts")
        .eq("id", tid)
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not topic_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    t = topic_res.data[0]
    subtopics = list(t.get("prerequisites") or t.get("key_concepts") or [])
    _subtopic_progress_store[(uid, tid)] = list(payload.completed_subtopics)
    result = _compute_subtopic_payload(subtopics, payload.completed_subtopics)

    # Sync partial/full subtopic progress to topic_mastery
    subj_res = sb.table("subjects").select("name").eq("id", t["subject_id"]).limit(1).execute()
    subject_name = subj_res.data[0]["name"] if subj_res.data else "General"
    pct = float(result["progress_percent"])
    new_status = "mastered" if pct >= 100 and result["total_count"] > 0 else ("learning" if pct > 0 else "weak")

    existing = (
        sb.table("topic_mastery")
        .select("id, mastery_score, status")
        .eq("user_id", uid)
        .eq("subject", subject_name)
        .eq("topic", t["title"])
        .limit(1)
        .execute()
    )
    if existing.data:
        prev = existing.data[0]
        score = max(float(prev.get("mastery_score") or 0), pct)
        final_status = "mastered" if prev.get("status") == "mastered" else new_status
        sb.table("topic_mastery").update(
            {"topic_id": tid, "subject_id": t["subject_id"], "mastery_score": score, "status": final_status}
        ).eq("id", prev["id"]).execute()
    elif pct > 0:
        sb.table("topic_mastery").insert(
            {
                "user_id": uid,
                "subject_id": t["subject_id"],
                "topic_id": tid,
                "subject": subject_name,
                "topic": t["title"],
                "mastery_score": pct,
                "attempts_count": 1,
                "correct_count": result["completed_count"],
                "status": new_status,
                "recommended_difficulty": "medium",
            }
        ).execute()

    return {"topic_id": tid, **result}
