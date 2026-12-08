"""Проверка правил автопубликации событий из VK (scripts/import_vk_events.py)."""
from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "import_vk_events.py"
NOW = datetime(2026, 11, 18, 1, 0, tzinfo=timezone(timedelta(hours=3)))


def load_module():
    spec = importlib.util.spec_from_file_location("import_vk_events", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def vk_import():
    return load_module()


def event(**overrides):
    base = {
        "title": "Открытая лекция",
        "start_at": "2026-12-01T18:30:00+03:00",
        "end_at": "2026-12-01T20:00:00+03:00",
        "location": "Большая Семёновская, 38",
        "source_url": "https://vk.com/wall-1_2",
        "source_text": "Подробный текст публикации о мероприятии для проверки.",
        "published_at": "2026-11-17T12:00:00+03:00",
    }
    base.update(overrides)
    return base


def test_valid_event_passes(vk_import):
    assert vk_import.validate_event(event(), now=NOW) == []


def test_event_without_end_is_allowed(vk_import):
    assert vk_import.validate_event(event(end_at=None), now=NOW) == []


def test_missing_location_and_bad_source_rejected(vk_import):
    errors = vk_import.validate_event(
        event(location="", source_url="https://example.com/event"), now=NOW
    )
    joined = "; ".join(errors)
    assert "место" in joined
    assert "vk.com" in joined


def test_past_date_and_end_before_start_rejected(vk_import):
    errors = vk_import.validate_event(
        event(start_at="2026-11-01T10:00:00+03:00", end_at="2026-11-01T09:00:00+03:00"),
        now=NOW,
    )
    joined = "; ".join(errors)
    assert "уже прошла" in joined
    assert "окончание" in joined


def test_deadline_after_start_and_unsafe_registration_rejected(vk_import):
    errors = vk_import.validate_event(
        event(
            registration_deadline="2026-12-02T10:00:00+03:00",
            registration_url="javascript:alert(1)",
        ),
        now=NOW,
    )
    joined = "; ".join(errors)
    assert "дедлайн" in joined
    assert "регистрации" in joined


class FakeApi:
    def __init__(self):
        self.calls = []

    def call(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if path == "/api/admin/imports/text":
            return {"id": "drf_test"}
        if path == "/api/admin/drafts/drf_test":
            return {"id": "drf_test", "status": "needs_review"}
        if path.endswith("/approve"):
            return {"id": "evt_test"}
        return {}


def test_valid_event_is_published_after_draft(vk_import):
    api = FakeApi()
    draft_id, status, errors = vk_import.import_event(api, event(), publish=True, now=NOW)

    assert draft_id == "drf_test"
    assert status == "published:evt_test"
    assert errors == []
    methods = [f"{method} {path}" for method, path, _ in api.calls]
    assert methods[0] == "POST /api/admin/imports/text"
    assert "PATCH /api/admin/drafts/drf_test" in methods
    assert "POST /api/admin/drafts/drf_test/approve" in methods


def test_invalid_event_stays_in_draft(vk_import):
    api = FakeApi()
    draft_id, status, errors = vk_import.import_event(
        api, event(location=""), publish=True, now=NOW
    )

    assert draft_id == "drf_test"
    assert status == "needs_review"
    assert any("место" in error for error in errors)
    methods = [f"{method} {path}" for method, path, _ in api.calls]
    assert not any("approve" in method for method in methods)
    patch = next(payload for method, _, payload in api.calls if method == "PATCH")
    assert "Автопроверка не пройдена" in patch["note"]
    assert patch["fields"]["certificate_mentioned_in_source"] is None
