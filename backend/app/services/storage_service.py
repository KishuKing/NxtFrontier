"""Supabase private Storage service and file validation."""

import mimetypes
import re
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings
from app.core.supabase_client import get_supabase_client
from app.services.extractors.dispatcher import ALLOWED_EXTENSIONS

SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


@lru_cache
def resolve_bucket_name() -> str:
    """Resolve the active Supabase storage bucket, verifying it exists."""
    settings = get_settings()
    sb = get_supabase_client()
    buckets = {b.name for b in sb.storage.list_buckets()}
    if settings.supabase_storage_bucket in buckets:
        return settings.supabase_storage_bucket
    if "learnsphere-documents" in buckets:
        return "learnsphere-documents"
    raise RuntimeError(
        f"Configured storage bucket '{settings.supabase_storage_bucket}' not found. "
        f"Available buckets: {sorted(buckets)}"
    )


def sanitize_filename(filename: str) -> str:
    """Sanitize a filename for safe storage paths."""
    base = Path(filename).name.strip() or "document"
    return SAFE_NAME_RE.sub("_", base)


async def validate_upload_file(upload: UploadFile) -> tuple[str, bytes, str, str]:
    """Validate uploaded file extension, size, and non-empty bytes.

    Returns (safe_filename, file_bytes, file_category, mime_type).
    """
    settings = get_settings()
    if not upload.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is missing a filename.",
        )

    ext = Path(upload.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported file type '{ext}' for '{upload.filename}'. "
                f"Supported: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            ),
        )

    file_bytes = await upload.read()
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file '{upload.filename}' is empty.",
        )

    if len(file_bytes) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"File '{upload.filename}' exceeds maximum size of "
                f"{settings.max_upload_size_mb} MB."
            ),
        )

    safe_name = sanitize_filename(upload.filename)
    guessed_mime, _ = mimetypes.guess_type(safe_name)
    mime_type = upload.content_type or guessed_mime or "application/octet-stream"
    file_category = ALLOWED_EXTENSIONS[ext]
    return safe_name, file_bytes, file_category, mime_type


def upload_to_private_bucket(
    user_id: str,
    safe_filename: str,
    file_bytes: bytes,
    mime_type: str,
) -> str:
    """Upload file bytes to the Supabase private Storage bucket and return storage_path."""
    sb = get_supabase_client()
    bucket = resolve_bucket_name()
    storage_path = f"{user_id}/{uuid4()}_{safe_filename}"

    sb.storage.from_(bucket).upload(
        path=storage_path,
        file=file_bytes,
        file_options={"content-type": mime_type, "upsert": "false"},
    )
    return storage_path


def download_from_private_bucket(storage_path: str) -> bytes:
    """Download file bytes from the Supabase private Storage bucket."""
    sb = get_supabase_client()
    bucket = resolve_bucket_name()
    return sb.storage.from_(bucket).download(storage_path)


def create_signed_url(storage_path: str, expires_in: int = 3600) -> str | None:
    """Generate a temporary signed URL for a private storage object."""
    sb = get_supabase_client()
    bucket = resolve_bucket_name()
    res = sb.storage.from_(bucket).create_signed_url(storage_path, expires_in)
    if isinstance(res, dict):
        return res.get("signedURL") or res.get("signedUrl")
    return None
