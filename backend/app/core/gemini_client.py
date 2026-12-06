"""Google Gemini API client wrapper with jittered exponential backoff, Retry-After, and logged fallback."""

import json
import logging
import random
import time
from functools import lru_cache
from typing import Any, List, Optional, Type, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from app.core.config import get_settings

logger = logging.getLogger("learnsphere.gemini")

T = TypeVar("T", bound=BaseModel)

BACKOFF_SCHEDULE_SECONDS = [2.0, 5.0, 10.0, 20.0]
DEFAULT_FALLBACK_MODELS: List[str] = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.6-flash",
]


class GeminiConfigError(RuntimeError):
    """Raised when GEMINI_API_KEY is not configured."""


@lru_cache
def get_gemini_client() -> genai.Client:
    """Create and cache a Google GenAI client."""
    settings = get_settings()
    if not settings.gemini_api_key:
        raise GeminiConfigError("GEMINI_API_KEY must be set in backend/.env")
    return genai.Client(api_key=settings.gemini_api_key)


def _candidate_models(preferred: Optional[str] = None) -> List[str]:
    settings = get_settings()
    candidates: List[str] = []
    for m in (
        preferred,
        settings.gemini_model,
        settings.gemini_fallback_model,
        *DEFAULT_FALLBACK_MODELS,
    ):
        if m and m != "gemini-2.5-flash" and m not in candidates:
            candidates.append(m)
    return candidates


def _status_code_of(exc: Exception) -> Optional[int]:
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    return getattr(exc, "status_code", None)


def _is_permanent_client_error(exc: Exception) -> bool:
    code = _status_code_of(exc)
    return code in (400, 401, 403)


def _is_retryable_error(exc: Exception) -> bool:
    if _is_permanent_client_error(exc):
        return False
    code = _status_code_of(exc)
    if code in (429, 500, 502, 503, 504):
        return True
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in ("503", "429", "unavailable", "rate limit", "high demand", "overloaded")
    )


def _extract_retry_after_seconds(exc: Exception) -> Optional[float]:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if headers:
        raw = headers.get("Retry-After") or headers.get("retry-after")
        if raw:
            try:
                return max(0.5, float(raw))
            except ValueError:
                pass
    return None


def _compute_wait_seconds(attempt: int, exc: Exception) -> float:
    retry_after = _extract_retry_after_seconds(exc)
    if retry_after is not None:
        return retry_after + random.uniform(0.1, 0.5)
    base = BACKOFF_SCHEDULE_SECONDS[min(attempt, len(BACKOFF_SCHEDULE_SECONDS) - 1)]
    return base + random.uniform(0.0, 1.0)


def _generate_with_retry(
    contents: object,
    config: types.GenerateContentConfig,
    parse_fn,
    model: Optional[str] = None,
    sleep_fn=time.sleep,
):
    """Execute a Gemini generate_content call with jittered backoff and model fallback."""
    settings = get_settings()
    client = get_gemini_client()
    max_retries = max(1, settings.gemini_max_retries)
    candidates = _candidate_models(model)

    last_error: Optional[Exception] = None
    for idx, candidate in enumerate(candidates):
        if idx > 0:
            logger.warning(
                "Switching to fallback Gemini model '%s' after previous model '%s' failed.",
                candidate,
                candidates[idx - 1],
            )
        else:
            logger.info("Calling Gemini model '%s'.", candidate)

        for attempt in range(max_retries):
            try:
                response = client.models.generate_content(
                    model=candidate,
                    contents=contents,
                    config=config,
                )
                result = parse_fn(response)
                logger.info("Gemini call succeeded using model '%s'.", candidate)
                return result, candidate
            except genai_errors.ClientError as exc:
                last_error = exc
                if _is_permanent_client_error(exc):
                    logger.error(
                        "Permanent Gemini client error (%s) on model '%s': %s",
                        _status_code_of(exc),
                        candidate,
                        exc,
                    )
                    raise
                if _status_code_of(exc) == 404:
                    logger.warning("Gemini model '%s' returned 404 Not Found; trying fallback.", candidate)
                    break
                if _is_retryable_error(exc) and attempt < max_retries - 1:
                    wait_s = _compute_wait_seconds(attempt, exc)
                    logger.warning(
                        "Retryable Gemini error (%s) on '%s' (attempt %d/%d). Sleeping %.2fs.",
                        _status_code_of(exc),
                        candidate,
                        attempt + 1,
                        max_retries,
                        wait_s,
                    )
                    sleep_fn(wait_s)
                    continue
                if _is_retryable_error(exc):
                    break
                raise
            except Exception as exc:
                last_error = exc
                if _is_permanent_client_error(exc):
                    raise
                if _is_retryable_error(exc) and attempt < max_retries - 1:
                    wait_s = _compute_wait_seconds(attempt, exc)
                    logger.warning(
                        "Retryable Gemini error on '%s' (attempt %d/%d): %s. Sleeping %.2fs.",
                        candidate,
                        attempt + 1,
                        max_retries,
                        exc,
                        wait_s,
                    )
                    sleep_fn(wait_s)
                    continue
                if _is_retryable_error(exc):
                    break
                raise

    if last_error:
        raise last_error
    raise RuntimeError("All Gemini model candidates failed.")


def generate_structured_json(
    prompt: str,
    response_schema: Type[T],
    system_instruction: Optional[str] = None,
    model: Optional[str] = None,
    sleep_fn=time.sleep,
) -> tuple[T, str]:
    """Generate structured JSON with jittered backoff on 503/429 and logged model fallback."""
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=response_schema,
        system_instruction=system_instruction,
        temperature=0.2,
    )

    def _parse_structured(response) -> T:
        if getattr(response, "parsed", None) is not None:
            return response.parsed  # type: ignore[return-value]
        if not getattr(response, "text", None):
            raise RuntimeError("Gemini returned an empty response.")
        return response_schema.model_validate_json(response.text)

    return _generate_with_retry(
        contents=prompt,
        config=config,
        parse_fn=_parse_structured,
        model=model,
        sleep_fn=sleep_fn,
    )


def generate_text(
    prompt: str,
    system_instruction: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.4,
    sleep_fn=time.sleep,
) -> tuple[str, str]:
    """Generate plain/markdown text with jittered backoff on 503/429 and logged model fallback."""
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
    )

    def _parse_text(response) -> str:
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise RuntimeError("Gemini returned an empty response.")
        return text

    return _generate_with_retry(
        contents=prompt,
        config=config,
        parse_fn=_parse_text,
        model=model,
        sleep_fn=sleep_fn,
    )


def extract_text_from_image_bytes(
    image_bytes: bytes,
    mime_type: str,
    prompt: str = (
        "Extract all readable text, headings, formulas, tables, and diagram labels "
        "from this image accurately. Preserve structure using Markdown."
    ),
    model: Optional[str] = None,
) -> str:
    """Use Gemini multimodal capabilities to extract text/content from an image."""
    client = get_gemini_client()
    contents = [
        types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
        prompt,
    ]
    last_error: Optional[Exception] = None
    for candidate in _candidate_models(model):
        try:
            response = client.models.generate_content(model=candidate, contents=contents)
            logger.info("Gemini Vision extraction succeeded using model '%s'.", candidate)
            return (response.text or "").strip()
        except Exception as exc:
            last_error = exc
            if _is_permanent_client_error(exc):
                raise
            if _status_code_of(exc) == 404 or _is_retryable_error(exc):
                logger.warning("Gemini Vision fallback from '%s' due to: %s", candidate, exc)
                continue
            raise
    if last_error:
        raise last_error
    return ""


def generate_structured_json_with_images(
    prompt: str,
    images: List[tuple[bytes, str]],
    response_schema: Type[T],
    system_instruction: Optional[str] = None,
    model: Optional[str] = None,
    sleep_fn=time.sleep,
) -> tuple[T, str]:
    """Generate structured JSON from a text prompt and one or more (bytes, mime_type) images."""
    contents: List[Any] = [prompt]
    for img_bytes, mime_type in images:
        contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime_type or "image/png"))

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=response_schema,
        system_instruction=system_instruction,
        temperature=0.2,
    )

    def _parse_structured(response) -> T:
        if getattr(response, "parsed", None) is not None:
            return response.parsed  # type: ignore[return-value]
        if not getattr(response, "text", None):
            raise RuntimeError("Gemini returned an empty response.")
        return response_schema.model_validate_json(response.text)

    return _generate_with_retry(
        contents=contents,
        config=config,
        parse_fn=_parse_structured,
        model=model,
        sleep_fn=sleep_fn,
    )
