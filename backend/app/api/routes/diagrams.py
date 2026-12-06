"""AI Diagram Practice & Evaluation routes."""

import base64
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.auth import resolve_user_id
from app.core.supabase_client import get_supabase_client
from app.services.diagram_service import evaluate_student_diagram, fetch_diagrams_for_module
from app.services.storage_service import upload_to_private_bucket

router = APIRouter(tags=["Diagram Practice"])

_PRACTICE_SESSIONS: Dict[str, Dict[str, Any]] = {}


class PracticeStartRequest(BaseModel):
    user_id: Optional[UUID] = None
    topic_id: UUID
    reference_diagram_id: str
    reference_diagram: Optional[Dict[str, Any]] = None


class DiagramEvaluateRequest(BaseModel):
    user_id: Optional[UUID] = None
    attempt_id: Optional[str] = None
    topic_id: UUID
    reference_diagram: Dict[str, Any]
    image_base64: str
    strokes: List[Dict[str, Any]] = Field(default_factory=list)


@router.get("/api/diagrams/topics")
def get_diagram_topics(
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Return cascading Subject -> Module -> Topic hierarchy for the authenticated student."""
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
        .select("*")
        .eq("user_id", uid)
        .in_("subject_id", subject_ids)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    topics = (
        sb.table("topics")
        .select("*")
        .eq("user_id", uid)
        .in_("subject_id", subject_ids)
        .order("sort_order")
        .execute()
        .data
        or []
    )

    topics_by_mod: Dict[str, List[Dict[str, Any]]] = {}
    for t in topics:
        mid = t.get("module_id")
        if mid:
            topics_by_mod.setdefault(mid, []).append({
                "id": t["id"],
                "title": t.get("title") or "Untitled Topic",
                "difficulty": t.get("difficulty") or "intermediate",
            })

    mods_by_subj: Dict[str, List[Dict[str, Any]]] = {}
    for m in modules:
        sid = m.get("subject_id")
        if sid:
            mods_by_subj.setdefault(sid, []).append({
                "id": m["id"],
                "title": m.get("title") or "Module",
                "topics": topics_by_mod.get(m["id"], []),
            })

    hierarchy = [
        {
            "id": s["id"],
            "title": s.get("title") or s.get("name") or "Subject",
            "modules": mods_by_subj.get(s["id"], []),
        }
        for s in subjects
    ]
    return {"subjects": hierarchy}


@router.get("/api/modules/{module_id}/diagrams")
def get_module_diagrams(
    module_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Fetch 1 verified educational diagram per topic in the selected module in parallel."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()

    mod_res = (
        sb.table("modules")
        .select("*")
        .eq("id", str(module_id))
        .eq("user_id", uid)
        .execute()
        .data
        or []
    )
    if not mod_res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found")

    mod = mod_res[0]
    subj_res = (
        sb.table("subjects")
        .select("*")
        .eq("id", mod["subject_id"])
        .eq("user_id", uid)
        .execute()
        .data
        or []
    )
    subj_title = (subj_res[0].get("title") or subj_res[0].get("name")) if subj_res else ""

    topics = (
        sb.table("topics")
        .select("*")
        .eq("module_id", str(module_id))
        .eq("user_id", uid)
        .order("sort_order")
        .execute()
        .data
        or []
    )

    diagrams = fetch_diagrams_for_module(topics, subject_title=subj_title or "")
    return {"module_id": str(module_id), "diagrams": diagrams}


@router.post("/api/diagrams/practice/start")
def start_diagram_practice(
    payload: PracticeStartRequest = Body(...),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Bind an attempt_id to topic_id and reference_diagram_id."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    attempt_id = str(uuid4())
    _PRACTICE_SESSIONS[attempt_id] = {
        "attempt_id": attempt_id,
        "user_id": uid,
        "topic_id": str(payload.topic_id),
        "reference_diagram_id": payload.reference_diagram_id,
        "reference_diagram": payload.reference_diagram or {},
    }
    return {
        "attempt_id": attempt_id,
        "topic_id": str(payload.topic_id),
        "reference_diagram_id": payload.reference_diagram_id,
    }


@router.post("/api/diagrams/evaluate")
def evaluate_diagram(
    payload: DiagramEvaluateRequest = Body(...),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Upload student PNG, grade on 5 weighted criteria via Gemini Vision, and persist attempt."""
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)
    sb = get_supabase_client()

    # Verify topic ownership
    topic_res = (
        sb.table("topics")
        .select("id, title")
        .eq("id", str(payload.topic_id))
        .eq("user_id", uid)
        .execute()
        .data
        or []
    )
    if not topic_res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    topic_title = topic_res[0].get("title") or "Topic"

    # Decode PNG base64
    raw_b64 = payload.image_base64.split(",", 1)[-1]
    try:
        png_bytes = base64.b64decode(raw_b64)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid base64 image") from exc

    attempt_id = payload.attempt_id or str(uuid4())
    storage_path = upload_to_private_bucket(
        user_id=uid,
        safe_filename=f"diagram_{attempt_id}.png",
        file_bytes=png_bytes,
        mime_type="image/png",
    )

    evaluation = evaluate_student_diagram(
        topic_title=topic_title,
        reference_diagram=payload.reference_diagram,
        student_png_bytes=png_bytes,
        strokes=payload.strokes,
    )

    record = {
        "id": attempt_id,
        "user_id": uid,
        "topic": topic_title,
        "target_diagram_json": payload.reference_diagram,
        "user_diagram_json": {
            "storage_path": storage_path,
            "strokes": payload.strokes,
        },
        "ai_feedback": evaluation,
        "score": evaluation["score"],
        "xp_earned": evaluation["xp_earned"],
    }
    try:
        sb.table("diagram_attempts").insert(record).execute()
    except Exception:
        pass

    return {
        "attempt_id": attempt_id,
        "topic_id": str(payload.topic_id),
        "topic": topic_title,
        "storage_path": storage_path,
        **evaluation,
    }


@router.get("/api/diagrams/attempts")
def list_diagram_attempts(
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """List diagram attempts isolated to the authenticated user_id."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    try:
        rows = (
            sb.table("diagram_attempts")
            .select("*")
            .eq("user_id", uid)
            .order("created_at", desc=True)
            .limit(30)
            .execute()
            .data
            or []
        )
    except Exception:
        rows = []
    return {"attempts": rows}


@router.get("/api/diagrams/attempts/{attempt_id}")
def get_diagram_attempt(
    attempt_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Get a single diagram attempt enforcing strict user_id isolation."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    rows = (
        sb.table("diagram_attempts")
        .select("*")
        .eq("id", str(attempt_id))
        .eq("user_id", uid)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found")
    return rows[0]
