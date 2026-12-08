"""Адаптеры расписания: локальный CSV и реальный ответ rasp.dmami.ru."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from app.config import REPO_ROOT
from app.integrations import timetable
from app.integrations.mospolytech import MospolytechError, parse_schedule, sync_group
from app.timeutil import to_public

from .conftest import make_group

FIXTURES = REPO_ROOT / "fixtures"
SAMPLE = FIXTURES / "sample_dmami_261-338.json"


def test_fixture_csv_sync_and_replace(db):
    result = timetable.sync_group(db, "261-338", "schedule_261-338.csv")
    assert result["created"] == 6
    assert result["replaced"] == 0

    again = timetable.sync_group(db, "261-338", "schedule_261-338.csv")
    assert again["replaced"] == 6
    assert again["created"] == 6


def test_fixture_file_guard_blocks_traversal():
    with pytest.raises(timetable.TimetableError):
        timetable.resolve_fixture("../backend/app/main.py")


def test_parse_real_schedule_sample():
    payload = json.loads(SAMPLE.read_text(encoding="utf-8"))
    sessions = parse_schedule(payload, date(2026, 11, 16), date(2026, 11, 22))

    assert len(sessions) == 10
    first = min(sessions, key=lambda item: item["start_at"])
    assert to_public(first["start_at"]).strftime("%Y-%m-%d %H:%M") == "2026-11-16 10:40"
    assert first["subject"] == "Введение в программирование"
    assert first["kind"] == "Лаб. работа"
    assert "Пр2662" in first["room"]


def test_parse_real_schedule_outside_semester():
    payload = json.loads(SAMPLE.read_text(encoding="utf-8"))
    with pytest.raises(MospolytechError):
        parse_schedule(payload, date(2025, 1, 1), date(2025, 1, 10))


def test_sync_group_uses_network(monkeypatch, db):
    payload = json.loads(SAMPLE.read_text(encoding="utf-8"))
    monkeypatch.setattr("app.integrations.mospolytech.fetch_schedule", lambda code: payload)

    result = sync_group(db, "261-338", date(2026, 11, 16), date(2026, 11, 22))

    assert result["created"] == 10
    group = result["group"]
    assert group.synced_at is not None
    assert "rasp.dmami.ru" in (group.schedule_source or "")


def test_list_groups_in_file():
    codes = timetable.list_groups_in_file(FIXTURES / "schedule_261-338.csv")
    assert codes == ["261-338"]
