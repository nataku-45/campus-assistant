"""Адаптер учебного расписания.

Реальный источник вузом пока не выдан, поэтому адаптер принимает согласованный
CSV/JSON-экспорт (например, выгрузку из деканата). Формат описан в docs/api.md.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import REPO_ROOT
from ..models import ClassSession, ScheduleCoverage, StudentGroup
from ..timeutil import PUBLIC_TZ, day_bounds_msk, moscow_date, to_utc_naive, utcnow

FIXTURES_DIR = REPO_ROOT / "fixtures"

DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y")
TIME_FORMATS = ("%H:%M", "%H:%M:%S", "%H.%M")


class TimetableError(ValueError):
    pass


def resolve_fixture(name: str) -> Path:
    candidate = (FIXTURES_DIR / name).resolve()
    if FIXTURES_DIR.resolve() not in candidate.parents and candidate.parent != FIXTURES_DIR.resolve():
        raise TimetableError("Файл должен находиться внутри каталога fixtures")
    if not candidate.is_file():
        raise TimetableError(f"Файл не найден: {name}")
    return candidate


def _parse_date(raw: str) -> date:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw.strip(), fmt).date()
        except ValueError:
            continue
    raise TimetableError(f"Не распознана дата: {raw!r}")


def _parse_time(raw: str) -> time:
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(raw.strip(), fmt).time()
        except ValueError:
            continue
    raise TimetableError(f"Не распознано время: {raw!r}")


def _row_to_session(row: dict, group_code: str) -> dict:
    start_day = _parse_date(row["date"])
    start = to_utc_naive(datetime.combine(start_day, _parse_time(row["start"]), tzinfo=PUBLIC_TZ))
    end = to_utc_naive(datetime.combine(start_day, _parse_time(row["end"]), tzinfo=PUBLIC_TZ))
    if end <= start:
        raise TimetableError(f"Окончание пары раньше начала: {row}")
    return {
        "subject": row["subject"].strip(),
        "start_at": start,
        "end_at": end,
        "room": (row.get("room") or "").strip() or None,
        "kind": (row.get("kind") or "").strip() or None,
    }


def parse_csv(path: Path, group_code: str) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig")
    sample = raw[:2000]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(raw), delimiter=delimiter)
    if not reader.fieldnames:
        raise TimetableError("В CSV нет заголовка")
    normalized_names = {name.strip().lower(): name for name in reader.fieldnames}
    required = {"group", "subject", "date", "start", "end"}
    missing = required - set(normalized_names)
    if missing:
        raise TimetableError(f"В CSV нет колонок: {', '.join(sorted(missing))}")

    rows = []
    for raw_row in reader:
        row = {key.strip().lower(): (value or "") for key, value in raw_row.items() if key}
        if (row.get("group") or "").strip() != group_code:
            continue
        rows.append(_row_to_session(row, group_code))
    return rows


def parse_json(path: Path, group_code: str) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    classes = payload if isinstance(payload, list) else payload.get("classes", [])
    rows = []
    for item in classes:
        if str(item.get("group", group_code)).strip() != group_code:
            continue
        rows.append(_row_to_session(item, group_code))
    return rows


def list_groups_in_file(path: Path) -> list[str]:
    """Коды групп, встречающиеся в согласованном CSV/JSON-экспорте."""
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        classes = payload if isinstance(payload, list) else payload.get("classes", [])
        return sorted({str(item.get("group", "")).strip() for item in classes if item.get("group")})
    raw = path.read_text(encoding="utf-8-sig")
    sample = raw[:2000]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(raw), delimiter=delimiter)
    names = {name.strip().lower(): name for name in (reader.fieldnames or [])}
    if "group" not in names:
        raise TimetableError("В CSV нет колонки group")
    return sorted({(row.get(names["group"]) or "").strip() for row in reader} - {""})


def sync_group(db: Session, group_code: str, source_file: str) -> dict:
    path = resolve_fixture(source_file)
    rows = parse_json(path, group_code) if path.suffix.lower() == ".json" else parse_csv(path, group_code)
    if not rows:
        raise TimetableError(f"В файле нет пар для группы {group_code}")

    group = db.scalar(select(StudentGroup).where(StudentGroup.code == group_code))
    if group is None:
        group = StudentGroup(id=f"group_{group_code.replace('-', '_')}", code=group_code)
        db.add(group)
        db.flush()
    db.refresh(group, with_for_update=True)
    group.synced_at = utcnow()
    group.schedule_source = f"fixtures/{path.name}"
    db.flush()

    first = moscow_date(min(row["start_at"] for row in rows))
    last = moscow_date(max(row["end_at"] for row in rows))
    start, _ = day_bounds_msk(first)
    _, end = day_bounds_msk(last)
    stale = db.scalars(
        select(ClassSession).where(
            ClassSession.group_id == group.id,
            ClassSession.start_at >= start,
            ClassSession.start_at < end,
        )
    ).all()
    for session in stale:
        db.delete(session)
    db.flush()

    for row in rows:
        db.add(ClassSession(group_id=group.id, source_version=path.name, **row))

    db.merge(ScheduleCoverage(group_id=group.id, first=first, last=last, source=group.schedule_source))
    db.commit()

    return {
        "group": group,
        "created": len(rows),
        "replaced": len(stale),
        "source": path.name,
    }


def list_groups(db: Session, query: str | None = None) -> list[StudentGroup]:
    statement = select(StudentGroup).order_by(StudentGroup.code)
    if query:
        statement = statement.where(StudentGroup.code.ilike(f"%{query.strip()}%"))
    return list(db.scalars(statement).all())


def schedule_for(db: Session, group_id: str, start: datetime, end: datetime) -> list[ClassSession]:
    return list(
        db.scalars(
            select(ClassSession)
            .where(
                ClassSession.group_id == group_id,
                ClassSession.start_at < end,
                ClassSession.end_at > start,
            )
            .order_by(ClassSession.start_at)
        ).all()
    )
