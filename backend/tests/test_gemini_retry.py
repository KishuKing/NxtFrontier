"""Unit tests for Gemini 503/429 retry, Retry-After, permanent errors, and model fallback."""

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel

from app.core.gemini_client import generate_structured_json


class DummySchema(BaseModel):
    answer: str


def _make_api_error(code: int, message: str, retry_after: str | None = None):
    headers = {"Retry-After": retry_after} if retry_after else {}
    resp = SimpleNamespace(headers=headers, status_code=code)
    err = genai_errors.ServerError(code, {"error": {"code": code, "message": message}}, resp)
    return err


def _make_client_error(code: int, message: str):
    resp = SimpleNamespace(headers={}, status_code=code)
    return genai_errors.ClientError(code, {"error": {"code": code, "message": message}}, resp)


def test_503_retries_with_backoff_and_succeeds() -> None:
    sleeps: list[float] = []
    calls = {"count": 0}

    def fake_generate(**_kwargs):
        calls["count"] += 1
        if calls["count"] < 3:
            raise _make_api_error(503, "503 UNAVAILABLE high demand")
        return SimpleNamespace(parsed=DummySchema(answer="ok"), text='{"answer":"ok"}')

    fake_client = MagicMock()
    fake_client.models.generate_content.side_effect = fake_generate

    with patch("app.core.gemini_client.get_gemini_client", return_value=fake_client):
        result, model_used = generate_structured_json(
            prompt="test",
            response_schema=DummySchema,
            model="gemini-3.5-flash-lite",
            sleep_fn=sleeps.append,
        )

    assert result.answer == "ok"
    assert model_used == "gemini-3.5-flash-lite"
    assert calls["count"] == 3
    assert len(sleeps) == 2
    assert 2.0 <= sleeps[0] <= 3.0
    assert 5.0 <= sleeps[1] <= 6.0


def test_429_respects_retry_after_header() -> None:
    sleeps: list[float] = []
    calls = {"count": 0}

    def fake_generate(**_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise _make_api_error(429, "429 rate limit", retry_after="7")
        return SimpleNamespace(parsed=DummySchema(answer="ok"), text='{"answer":"ok"}')

    fake_client = MagicMock()
    fake_client.models.generate_content.side_effect = fake_generate

    with patch("app.core.gemini_client.get_gemini_client", return_value=fake_client):
        result, _ = generate_structured_json(
            prompt="test",
            response_schema=DummySchema,
            model="gemini-3.5-flash-lite",
            sleep_fn=sleeps.append,
        )

    assert result.answer == "ok"
    assert len(sleeps) == 1
    assert 7.0 <= sleeps[0] <= 7.6


def test_permanent_401_does_not_retry() -> None:
    sleeps: list[float] = []
    fake_client = MagicMock()
    fake_client.models.generate_content.side_effect = _make_client_error(401, "Invalid API key")

    with patch("app.core.gemini_client.get_gemini_client", return_value=fake_client):
        with pytest.raises(genai_errors.ClientError):
            generate_structured_json(
                prompt="test",
                response_schema=DummySchema,
                model="gemini-3.5-flash-lite",
                sleep_fn=sleeps.append,
            )

    assert fake_client.models.generate_content.call_count == 1
    assert sleeps == []


def test_503_exhaustion_switches_to_fallback_and_logs(caplog) -> None:
    sleeps: list[float] = []

    def fake_generate(model: str, **_kwargs):
        if model == "gemini-3.5-flash-lite":
            raise _make_api_error(503, "503 UNAVAILABLE")
        return SimpleNamespace(parsed=DummySchema(answer="fallback-ok"), text='{"answer":"fallback-ok"}')

    fake_client = MagicMock()
    fake_client.models.generate_content.side_effect = fake_generate

    with caplog.at_level(logging.WARNING, logger="learnsphere.gemini"):
        with patch("app.core.gemini_client.get_gemini_client", return_value=fake_client):
            result, model_used = generate_structured_json(
                prompt="test",
                response_schema=DummySchema,
                model="gemini-3.5-flash-lite",
                sleep_fn=sleeps.append,
            )

    assert result.answer == "fallback-ok"
    assert model_used == "gemini-3.5-flash"
    assert any("Switching to fallback Gemini model 'gemini-3.5-flash'" in rec.message for rec in caplog.records)
