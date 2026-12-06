"""Document upload, security scanning, listing, deletion, and per-file learning routes."""

import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, File, Form, Header, HTTPException, Query, UploadFile, status

import security_scanner
from app.core.auth import resolve_user_id
from app.core.config import get_settings
from app.core.supabase_client import get_supabase_client
from app.services.chunker import chunk_segments
from app.services.extractors.base import ExtractionError
from app.services.extractors.dispatcher import extract_document
from app.services.storage_service import (
    create_signed_url,
    upload_to_private_bucket,
    validate_upload_file,
)

router = APIRouter(prefix="/api/documents", tags=["Documents"])


def _validate_uuid(value: str, field_name: str = "user_id") -> str:
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid UUID for {field_name}: '{value}'",
        ) from exc


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_documents(
    user_id: str = Form(...),
    files: List[UploadFile] = File(...),
    subject: str = Form("General"),
    instruction: Optional[str] = Form(None),
) -> Dict[str, Any]:
    """Upload one or more documents to private Supabase Storage, extract text, and chunk."""
    uid = _validate_uuid(user_id, "user_id")
    for field_label, field_val in [("subject", subject), ("instruction", instruction or "")]:
        ok_text, reason_text = security_scanner.sanitize_and_check_text_for_injection(field_val)
        if not ok_text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Security check failed for {field_label}: {reason_text}",
            )

    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one file must be provided.",
        )

    validated = []
    for upload in files:
        validated.append(await validate_upload_file(upload))

    sb = get_supabase_client()
    uploaded_records: List[Dict[str, Any]] = []

    for safe_name, file_bytes, file_category, mime_type in validated:
        # Filename security check (null bytes, path traversal, double extensions)
        ok_name, reason_name = security_scanner.validate_filename_security(safe_name)
        if not ok_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Security check failed for '{safe_name}': {reason_name}",
            )

        # Multi-layer security scan before storing or extracting
        ext = Path(safe_name).suffix.lower()
        temp_path: Optional[str] = None
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                tmp.write(file_bytes)
                temp_path = tmp.name
            scan_result = security_scanner.scan_document(temp_path, safe_name)
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

        if scan_result.get("status") != "SAFE":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Security check failed for '{safe_name}' "
                    f"({scan_result.get('status', 'REJECTED')}): {scan_result.get('reason', 'Unsafe file')}"
                ),
            )

        storage_path = upload_to_private_bucket(
            user_id=uid,
            safe_filename=safe_name,
            file_bytes=file_bytes,
            mime_type=mime_type,
        )

        # Extract text and provenance immediately so chunks are ready for analysis
        try:
            extraction = extract_document(safe_name, file_bytes)
            segments = extraction.segments
            extracted_segments = [s for s in segments if s.status == "extracted" and s.text.strip()]
            chunks = chunk_segments(extracted_segments)
            raw_text = "\n\n".join(
                f"[{seg.section_label or ('Slide ' + str(seg.slide_number) if seg.slide_number else 'Page ' + str(seg.page_number or 1))}]\n{seg.text}"
                for seg in extracted_segments
            )
            ok_extracted, reason_extracted = security_scanner.sanitize_and_check_text_for_injection(raw_text)
            if not ok_extracted:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Security check failed for '{safe_name}': {reason_extracted}",
                )
            extraction_detail_status = extraction.extraction_status
            extraction_status = "failed" if extraction_detail_status == "failed" else "completed"
            doc_status = "failed" if extraction_detail_status == "failed" else "ready"
            extraction_warnings = extraction.warnings
            empty_pages = extraction.empty_pages
            empty_slides = extraction.empty_slides
            extraction_methods = sorted({s.extraction_method for s in segments if s.extraction_method != "none"})
            extraction_error = "; ".join(extraction_warnings) if extraction_detail_status == "failed" else None
        except ExtractionError as exc:
            segments = []
            chunks = []
            raw_text = ""
            extraction_detail_status = "failed"
            extraction_status = "failed"
            doc_status = "failed"
            extraction_warnings = [str(exc)]
            empty_pages = []
            empty_slides = []
            extraction_methods = []
            extraction_error = str(exc)

        pages = {s.page_number for s in segments if s.page_number is not None}
        slides = {s.slide_number for s in segments if s.slide_number is not None}

        doc_payload: Dict[str, Any] = {
            "user_id": uid,
            "title": Path(safe_name).stem,
            "subject": subject.strip() or "General",
            "file_name": safe_name,
            "file_type": file_category,
            "storage_path": storage_path,
            "mime_type": mime_type,
            "file_size": len(file_bytes),
            "raw_text": raw_text,
            "instruction": instruction,
            "status": doc_status,
            "extraction_status": extraction_status,
            "metadata": {
                "page_count": len(pages),
                "slide_count": len(slides),
                "segment_count": len(segments),
                "chunk_count": len(chunks),
                "extraction_detail_status": extraction_detail_status,
                "extraction_methods": extraction_methods,
                "empty_pages": empty_pages,
                "empty_slides": empty_slides,
                "warnings": extraction_warnings,
                "extraction_error": extraction_error,
                "security_scan": {
                    "status": scan_result.get("status"),
                    "sha256": scan_result.get("sha256"),
                },
            },
        }

        doc_res = sb.table("documents").insert(doc_payload).execute()
        if not doc_res.data:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to save document metadata for '{safe_name}'.",
            )
        doc_row = doc_res.data[0]
        doc_id = doc_row["id"]

        if chunks:
            chunk_rows = [
                {
                    "document_id": doc_id,
                    "user_id": uid,
                    "subject": doc_payload["subject"],
                    "content": chunk.content,
                    "chunk_index": chunk.chunk_index,
                    "source_page": chunk.page_number,
                    "source_slide": chunk.slide_number,
                    "metadata": {
                        "source_filename": safe_name,
                        "section_label": chunk.section_label,
                        "token_estimate": chunk.token_estimate,
                    },
                }
                for chunk in chunks
            ]
            sb.table("document_chunks").insert(chunk_rows).execute()

        uploaded_records.append(
            {
                "id": doc_id,
                "file_name": doc_row["file_name"],
                "file_type": doc_row["file_type"],
                "storage_path": doc_row["storage_path"],
                "status": doc_row["status"],
                "extraction_status": doc_row["extraction_status"],
                "chunk_count": len(chunks),
                "metadata": doc_row["metadata"],
            }
        )

    return {
        "uploaded_count": len(uploaded_records),
        "documents": uploaded_records,
    }


@router.get("")
def list_documents(
    user_id: str = Query(..., description="User UUID"),
) -> Dict[str, Any]:
    """List all uploaded documents for a user."""
    uid = _validate_uuid(user_id, "user_id")
    sb = get_supabase_client()
    res = (
        sb.table("documents")
        .select(
            "id, title, subject, topic, file_name, file_type, file_size, "
            "status, extraction_status, processing_job_id, metadata, created_at, updated_at"
        )
        .eq("user_id", uid)
        .order("created_at", desc=True)
        .execute()
    )
    return {"documents": res.data or []}


@router.get("/{document_id}")
def get_document_detail(
    document_id: str,
    user_id: str = Query(..., description="User UUID"),
) -> Dict[str, Any]:
    """Fetch a single document, its chunks, and a temporary signed Storage URL."""
    doc_id = _validate_uuid(document_id, "document_id")
    uid = _validate_uuid(user_id, "user_id")
    sb = get_supabase_client()

    doc_res = (
        sb.table("documents")
        .select("*")
        .eq("id", doc_id)
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not doc_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    doc = doc_res.data[0]
    signed_url = None
    if doc.get("storage_path"):
        signed_url = create_signed_url(doc["storage_path"])

    chunks_res = (
        sb.table("document_chunks")
        .select("id, chunk_index, content, source_page, source_slide, subject_id, module_id, topic_id, metadata")
        .eq("document_id", doc_id)
        .eq("user_id", uid)
        .order("chunk_index")
        .execute()
    )

    return {
        "document": doc,
        "signed_url": signed_url,
        "chunks": chunks_res.data or [],
    }


@router.get("/{document_id}/learning")
def get_document_learning(
    document_id: str,
    user_id: Optional[str] = Query(default=None, description="User UUID"),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Return the topics, modules, and subjects derived from a single document."""
    doc_id = _validate_uuid(document_id, "document_id")
    uid = resolve_user_id(authorization, user_id)
    sb = get_supabase_client()

    doc_res = (
        sb.table("documents")
        .select("id, title, file_name, file_type, subject, status, created_at")
        .eq("id", doc_id)
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not doc_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    srcs = (
        sb.table("topic_document_sources")
        .select("topic_id, source_page, source_slide")
        .eq("document_id", doc_id)
        .eq("user_id", uid)
        .execute()
        .data
        or []
    )
    topic_ids = list({s["topic_id"] for s in srcs if s.get("topic_id")})
    if not topic_ids:
        return {
            "document": doc_res.data[0],
            "topics": [],
            "modules": [],
            "subjects": [],
        }

    topics = (
        sb.table("topics")
        .select("*")
        .eq("user_id", uid)
        .in_("id", topic_ids)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    mod_ids = list({t["module_id"] for t in topics if t.get("module_id")})
    subj_ids = list({t["subject_id"] for t in topics if t.get("subject_id")})

    modules = (
        sb.table("modules").select("*").eq("user_id", uid).in_("id", mod_ids).order("sort_order").execute().data or []
        if mod_ids
        else []
    )
    subjects = (
        sb.table("subjects").select("*").eq("user_id", uid).in_("id", subj_ids).order("sort_order").execute().data or []
        if subj_ids
        else []
    )

    return {
        "document": doc_res.data[0],
        "topics": topics,
        "modules": modules,
        "subjects": subjects,
    }


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    user_id: Optional[str] = Query(default=None, description="User UUID"),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Delete a user-owned document, its chunks, source mappings, and Supabase Storage object."""
    doc_id = _validate_uuid(document_id, "document_id")
    uid = resolve_user_id(authorization, user_id)
    sb = get_supabase_client()
    settings = get_settings()

    doc_res = (
        sb.table("documents")
        .select("id, file_name, storage_path")
        .eq("id", doc_id)
        .eq("user_id", uid)
        .limit(1)
        .execute()
    )
    if not doc_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    doc = doc_res.data[0]

    if doc.get("storage_path"):
        try:
            sb.storage.from_(settings.supabase_storage_bucket).remove([doc["storage_path"]])
        except Exception:
            pass

    sb.table("topic_document_sources").delete().eq("document_id", doc_id).eq("user_id", uid).execute()
    sb.table("document_chunks").delete().eq("document_id", doc_id).eq("user_id", uid).execute()
    sb.table("documents").delete().eq("id", doc_id).eq("user_id", uid).execute()

    return {
        "deleted": True,
        "document_id": doc_id,
        "file_name": doc.get("file_name") or "",
    }
