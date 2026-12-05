"""Thread-safe Supabase client factory using the backend service-role key."""

import threading

from supabase import Client, create_client

from app.core.config import get_settings

_thread_local = threading.local()


class SupabaseConfigError(RuntimeError):
    """Raised when required Supabase environment variables are missing."""


def get_supabase_client() -> Client:
    """Return a thread-local Supabase client with service-role privileges."""
    client: Client | None = getattr(_thread_local, "client", None)
    if client is not None:
        return client

    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise SupabaseConfigError(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in backend/.env"
        )
    client = create_client(settings.supabase_url, settings.supabase_service_role_key)
    _thread_local.client = client
    return client
