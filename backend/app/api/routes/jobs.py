"""Processing job routes for analyzing uploaded notes and tracking job progress."""

from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.auth import resolve_user_id
from app.core.supabase_client import get_supabase_client
from app.services.intelligence_pipeline import (
    create_processing_job,
    find_active_job,
    run_intelligence_pipeline,
)

router = APIRouter(tags=["Processing Jobs"])


class ProcessJobRequest(BaseModel):
    """Request payload to analyze uploaded documents and generate topic cards."""

    user_id: Optional[UUID] = None
    document_ids: Optional[List[UUID]] = Field(
        default=None,
        description="Specific document IDs to analyze. If omitted, analyzes all extracted documents for the user.",
    )
    run_async: bool = Field(
        default=True,
        description="Run in background (true) or synchronously in request (false).",
    )


def _start_analysis(
    payload: ProcessJobRequest,
    background_tasks: BackgroundTasks,
    authorization: Optional[str],
) -> Dict[str, Any]:
    sb = get_supabase_client()
    uid = resolve_user_id(authorization, str(payload.user_id) if payload.user_id else None)

    if payload.document_ids:
        doc_ids = [str(d) for d in payload.document_ids]
    else:
        docs_res = (
            sb.table("documents")
            .select("id")
            .eq("user_id", uid)
            .eq("extraction_status", "completed")
            .execute()
        )
        doc_ids = [row["id"] for row in (docs_res.data or [])]

    if not doc_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No extracted documents found to analyze.",
        )

    # Prevent accidental duplicate processing for the same document set
    existing_job = find_active_job(uid, doc_ids)
    if existing_job:
        return {
            "job_id": existing_job["id"],
            "status": existing_job["status"],
            "stage": existing_job["stage"],
            "progress": existing_job["progress"],
            "document_ids": doc_ids,
            "deduplicated": True,
        }

    job = create_processing_job(uid, doc_ids)
    job_id = job["id"]

    if payload.run_async:
        background_tasks.add_task(run_intelligence_pipeline, job_id, uid, doc_ids)
        return {
            "job_id": job_id,
            "status": job["status"],
            "stage": job["stage"],
            "progress": job["progress"],
            "document_ids": doc_ids,
        }

    return run_intelligence_pipeline(job_id, uid, doc_ids)


@router.post("/api/jobs/process", status_code=status.HTTP_202_ACCEPTED)
def start_processing_job(
    payload: ProcessJobRequest,
    background_tasks: BackgroundTasks,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Start multi-document analysis job."""
    return _start_analysis(payload, background_tasks, authorization)


@router.post("/api/documents/analyze", status_code=status.HTTP_202_ACCEPTED)
def analyze_documents_alias(
    payload: ProcessJobRequest,
    background_tasks: BackgroundTasks,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Alias for analyzing uploaded documents and generating topic cards."""
    return _start_analysis(payload, background_tasks, authorization)


def _fetch_job_status(job_id: UUID, user_id: Optional[UUID], authorization: Optional[str]) -> Dict[str, Any]:
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    res = (
        sb.table("processing_jobs")
        .select("*")
        .eq("id", str(job_id))
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    return {"job": res.data[0]}


@router.get("/api/jobs/{job_id}")
def get_job_status(
    job_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Fetch current status, stage, and progress of a processing job."""
    return _fetch_job_status(job_id, user_id, authorization)


@router.get("/api/processing-jobs/{job_id}")
def get_processing_job_alias(
    job_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Alias for polling processing job status."""
    return _fetch_job_status(job_id, user_id, authorization)


def _retry_failed_job(
    job_id: UUID,
    user_id: Optional[UUID],
    run_async: bool,
    background_tasks: BackgroundTasks,
    authorization: Optional[str],
) -> Dict[str, Any]:
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    jid = str(job_id)

    res = (
        sb.table("processing_jobs")
        .select("*")
        .eq("id", jid)
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")

    job = res.data[0]
    if job["status"] in ("queued", "processing"):
        return {
            "job_id": jid,
            "status": job["status"],
            "stage": job["stage"],
            "progress": job["progress"],
        }

    doc_ids = (job.get("metadata") or {}).get("document_ids") or []
    if not doc_ids:
        docs_res = (
            sb.table("documents")
            .select("id")
            .eq("user_id", uid)
            .eq("extraction_status", "completed")
            .execute()
        )
        doc_ids = [r["id"] for r in (docs_res.data or [])]

    if not doc_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No extracted documents found to retry.",
        )

    sb.table("processing_jobs").update(
        {
            "status": "queued",
            "stage": "retrying_analysis",
            "progress": 10,
            "error_message": None,
            "completed_at": None,
        }
    ).eq("id", jid).eq("user_id", uid).execute()

    if run_async:
        background_tasks.add_task(run_intelligence_pipeline, jid, uid, doc_ids)
        return {
            "job_id": jid,
            "status": "queued",
            "stage": "retrying_analysis",
            "progress": 10,
            "document_ids": doc_ids,
        }

    return run_intelligence_pipeline(jid, uid, doc_ids)


@router.post("/api/jobs/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
@router.post("/api/processing-jobs/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_processing_job(
    job_id: UUID,
    background_tasks: BackgroundTasks,
    user_id: Optional[UUID] = Query(default=None),
    run_async: bool = Query(default=True),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Retry only the failed AI analysis stage, preserving extracted chunks."""
    return _retry_failed_job(job_id, user_id, run_async, background_tasks, authorization)


@router.post("/api/jobs/{job_id}/cancel")
def cancel_processing_job(
    job_id: UUID,
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Allow the student to manually stop/cancel an active AI analysis job."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()
    jid = str(job_id)

    res = (
        sb.table("processing_jobs")
        .select("id, status")
        .eq("id", jid)
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")

    sb.table("processing_jobs").update(
        {
            "status": "failed",
            "stage": "cancelled",
            "error_message": "Stopped manually by student.",
        }
    ).eq("id", jid).eq("user_id", uid).execute()

    return {"job_id": jid, "status": "failed", "stage": "cancelled"}
