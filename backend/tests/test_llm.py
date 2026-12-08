"""Контракт извлечения ИИ: строгий JSON, null вместо догадок, честные сбои."""
from __future__ import annotations

import json

import pytest

from app.config import settings
from app.integrations import llm


class FakeResponse:
    def __init__(self, status_code: int, payload: dict | str):
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload, ensure_ascii=False) if isinstance(payload, dict) else str(payload)

    def json(self) -> dict:
        if isinstance(self._payload, str):
            raise ValueError("not json")
        return self._payload


def chat_payload(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


@pytest.fixture()
def api_key(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    monkeypatch.setattr(settings, "llm_max_attempts", 1)


def test_without_key_reports_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    result = llm.extract("Текст публикации")
    assert result.status == "unavailable"
    assert "ai_unavailable" in result.flags
    assert result.extraction["title"]["value"] is None


def test_valid_json_is_normalized(monkeypatch, api_key):
    content = json.dumps(
        {
            "title": {"value": "Мастер-класс", "evidence": "Мастер-класс по портфолио"},
            "start_at": {"value": "2026-12-03T12:20:00+03:00", "evidence": "3 декабря, 12:20"},
            "end_at": {"value": "2026-12-03T13:50:00+03:00", "evidence": "13:50"},
            "registration_deadline": {"value": None, "evidence": None},
            "location": {"value": "А-302", "evidence": "ауд. А-302"},
            "organizer": {"value": None, "evidence": None},
            "eligibility": {"value": None, "evidence": None},
            "format": {"value": None, "evidence": None},
            "registration_url": {"value": None, "evidence": None},
            "certificate_mentioned_in_source": {"value": None, "evidence": None},
            "summary": {"value": "Разбор портфолио.", "evidence": "Разберём портфолио"},
            "needs_review": False,
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: FakeResponse(200, chat_payload(content)))

    result = llm.extract("Мастер-класс по портфолио 3 декабря 12:20, ауд. А-302")

    assert result.status == "ok"
    assert result.extraction["title"]["value"] == "Мастер-класс"
    assert result.extraction["location"]["evidence"] == "ауд. А-302"
    assert result.extraction["start_at"]["value"] == "2026-12-03T12:20:00+03:00"
    assert "needs_review" not in result.flags


def test_fenced_json_is_accepted(monkeypatch, api_key):
    content = "```json\n" + json.dumps({"title": {"value": "Лекция", "evidence": "Лекция"}}) + "\n```"
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: FakeResponse(200, chat_payload(content)))
    result = llm.extract("Лекция")
    assert result.status == "ok"
    assert result.extraction["title"]["value"] == "Лекция"


def test_unparsable_date_becomes_null_with_flag(monkeypatch, api_key):
    content = json.dumps(
        {
            "title": {"value": "Лекция", "evidence": "Лекция"},
            "start_at": {"value": "в следующую пятницу", "evidence": "в следующую пятницу"},
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: FakeResponse(200, chat_payload(content)))

    result = llm.extract("Лекция в следующую пятницу")

    assert result.extraction["start_at"]["value"] is None
    assert "date_unparsed:start_at" in result.flags


def test_invalid_json_is_reported(monkeypatch, api_key):
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: FakeResponse(200, chat_payload("не JSON")))
    result = llm.extract("Текст")
    assert result.status == "invalid"
    assert result.extraction["title"]["value"] is None


def test_rejected_key_is_unavailable(monkeypatch, api_key):
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: FakeResponse(401, {}))
    result = llm.extract("Текст")
    assert result.status == "unavailable"
    assert "ключ" in (result.error or "").lower()


def test_provider_failure_is_unavailable(monkeypatch, api_key):
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: FakeResponse(503, {}))
    result = llm.extract("Текст")
    assert result.status == "unavailable"
    assert "503" in (result.error or "")
