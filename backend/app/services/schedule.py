"""Подтверждённое расписание для календаря, карточки и планировщика."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..config import settings
from ..integrations import mospolytech, timetable
from ..models import ClassSession, ScheduleCoverage, StudentGroup
from ..timeutil import day_bounds_msk, moscow_date

ScheduleState = Literal["ready", "unavailable", "stale", "outside_coverage"]
SCHEDULE_MESSAGES: dict[ScheduleState, str] = {
    "ready": "Расписание подтверждено на выбранные даты.",
    "unavailable": "Расписание группы ещё не загружено или источник недоступен.",
    "stale": "Расписание группы устарело.",
    "outside_coverage": "Расписание не подтверждено на весь выбранный период.",
}
log = logging.getLogger(__name__)


@dataclass
class Schedule:
    state: ScheduleState
    synced_at: datetime | None
    source: str | None
    first: date | None = None
    last: date | None = None
    classes: list[ClassSession] = field(default_factory=list)
    complete: bool = True

    def covers(self, first: date, last: date) -> bool:
        return (self.state in {"ready", "outside_coverage"} and self.first is not None
                and self.last is not None and self.first <= first <= last <= self.last)


def _view(first: date, last: date, covered_first: date, covered_last: date,
          synced_at: datetime, source: str, classes: list[ClassSession], *, complete: bool = True) -> Schedule:
    state = "ready" if covered_first <= first <= last <= covered_last else "outside_coverage"
    return Schedule(state, synced_at, source, covered_first, covered_last, classes, complete)


def _lessons(group: StudentGroup, rows: list[dict]) -> list[ClassSession]:
    # Live reads have no database IDs; use a stable identifier for each timetable slot.
    lessons = []
    for row in rows:
        key = f"{group.id}:{row['start_at'].isoformat()}:{row['subject']}:{row['kind']}"
        lessons.append(ClassSession(id=f"live_{sha256(key.encode()).hexdigest()[:32]}", group_id=group.id, **row))
    return sorted(lessons, key=lambda lesson: lesson.start_at)


def _stored(db: Session, group: StudentGroup, first: date, last: date, now: datetime) -> Schedule:
    synced_at, source = group.synced_at, group.schedule_source
    if synced_at is None:
        return Schedule("unavailable", None, source)
    if now - synced_at > timedelta(hours=settings.schedule_fresh_hours):
        return Schedule("stale", synced_at, source)
    coverage = db.get(ScheduleCoverage, group.id)
    if coverage is not None and coverage.source == source:
        start, _ = day_bounds_msk(max(first, coverage.first))
        _, end = day_bounds_msk(min(last, coverage.last))
        classes = timetable.schedule_for(db, group.id, start, end) if start < end else []
        return _view(first, last, coverage.first, coverage.last, synced_at, coverage.source, classes,
                     complete=coverage.complete)
    # Older fixture imports can be verified against a single original file. A union
    # of historical SQL rows cannot establish coverage for days without lessons.
    if source and source.startswith("fixtures/"):
        try:
            path = timetable.resolve_fixture(source.removeprefix("fixtures/"))
            rows = (timetable.parse_json if path.suffix.lower() == ".json" else timetable.parse_csv)(path, group.code)
            if rows:
                covered_first = moscow_date(min(row["start_at"] for row in rows))
                covered_last = moscow_date(max(row["end_at"] for row in rows))
                start, _ = day_bounds_msk(first)
                _, end = day_bounds_msk(last)
                classes = _lessons(group, [row for row in rows if row["start_at"] < end and start < row["end_at"]])
                return _view(first, last, covered_first, covered_last, synced_at, source, classes)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass
    return Schedule("unavailable", synced_at, source)


def load_schedule(db: Session, group: StudentGroup, first: date, last: date, now: datetime,
                  *, save_live: bool = False) -> Schedule:
    stored = _stored(db, group, first, last, now)
    if not (settings.schedule_provider == "dmami" and settings.schedule_auto_sync):
        return stored

    source = f"{settings.dmami_base_url} ({group.code})"
    if stored.source == source and (stored.state == "ready" or
                                    (stored.state == "outside_coverage" and stored.complete)):
        # A current, complete official snapshot answers both covered and out-of-range dates.
        return stored
    try:
        payload = mospolytech.fetch_schedule(group.code, timeout=min(5.0, settings.dmami_timeout_seconds))
        covered_first, covered_last = mospolytech.schedule_bounds(payload)
        rows = (mospolytech.parse_schedule(payload, first, last, allow_empty=True)
                if first <= covered_last and covered_first <= last else [])
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return stored

    live = _view(first, last, covered_first, covered_last, now, source, _lessons(group, rows))
    # Cache one complete snapshot via the normal calendar entry point; the planner
    # and card can also verify dates directly without modifying the timetable.
    if save_live and (covered_last - covered_first).days <= 370:
        try:
            mospolytech.store_schedule(db, group.code, payload, covered_first, covered_last)
            return _stored(db, group, first, last, now)
        except (SQLAlchemyError, AttributeError, KeyError, TypeError, ValueError, OverflowError):
            db.rollback()
            log.warning("Не удалось сохранить снимок расписания", exc_info=True)
    return live
