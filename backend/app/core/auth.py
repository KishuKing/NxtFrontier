"""Supabase JWT authentication helper for backend routes."""

from typing import Optional
from uuid import UUID

from fastapi import Header, HTTPException, status

from app.core.supabase_client import get_supabase_client


def resolve_user_id(
    authorization: Optional[str] = Header(default=None),
    fallback_user_id: Optional[str] = None,
) -> str:
    """Resolve the authenticated user_id from a Supabase Bearer JWT when present.

    If an Authorization Bearer token is supplied, it is verified against Supabase Auth
    and its user.id is returned (ignoring any spoofed fallback_user_id).
    """
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token:
            sb = get_supabase_client()
            try:
                user_res = sb.auth.get_user(token)
                if user_res and user_res.user:
                    return user_res.user.id
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired authentication token.",
                ) from exc

    if fallback_user_id:
        try:
            return str(UUID(fallback_user_id))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid user_id UUID: '{fallback_user_id}'",
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
    )
