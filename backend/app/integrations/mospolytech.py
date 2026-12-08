"""Реальное расписание МосПолитеха (rasp.dmami.ru).

Источник — открытый сервис расписания университета, тот же, что использует
библиотека `mospolytech_api` (github.com/r4nd0lph-c/mospolytech_api).
Мы обращаемся к нему напрямую, без посредников и без обхода авторизации.
Другие сторонние сайты расписания не используются: адаптер работает только с
rasp.dmami.ru и с локальным fixture-экспортом для тестов.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import ClassSession, ScheduleCoverage, StudentGroup
from ..timeutil import PUBLIC_TZ, day_bounds_msk, to_utc_naive, utcnow

# Слоты звонков: индекс 1..7 соответствует ключам "1".."7" в ответе сервиса.
TIME_SECTIONS = {
    "morning": [
        ("09:00", "10:30"),
        ("10:40", "12:10"),
        ("12:20", "13:50"),
        ("14:30", "16:00"),
        ("16:10", "17:40"),
        ("17:50", "19:20"),
        ("19:30", "21:00"),
    ],
    "evening": [
        ("09:00", "10:30"),
        ("10:40", "12:10"),
        ("12:20", "13:50"),
        ("14:30", "16:00"),
        ("16:10", "17:40"),
        ("18:20", "19:40"),
        ("19:50", "21:10"),
    ],
}

HEADERS = {
    "referer": "https://rasp.dmami.ru/",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
}


class MospolytechError(ValueError):
    """Источник расписания недоступен или вернул некорректные данные."""


def _client(*, timeout: float | None = None) -> httpx.Client:
    return httpx.Client(
        base_url=settings.dmami_base_url,
        headers=HEADERS,
        timeout=settings.dmami_timeout_seconds if timeout is None else timeout,
    )


def fetch_group_codes() -> list[str]:
    try:
        with _client() as client:
            response = client.get("/groups-list.json")
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise MospolytechError(f"Список групп недоступен: {exc.__class__.__name__}") from exc
    groups = payload.get("groups")
    if not isinstance(groups, dict) or not groups:
        raise MospolytechError("Список групп пуст или имеет неожиданный формат")
    return sorted(str(code) for code in groups)


def fetch_schedule(group_code: str, *, timeout: float | None = None) -> dict:
    try:
        with _client(timeout=timeout) as client:
            response = client.get("/site/group", params={"group": group_code, "session": 0})
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise MospolytechError(f"Расписание недоступно: {exc.__class__.__name__}") from exc

    if response.status_code != 200:
        raise MospolytechError(f"Сервис расписания ответил кодом {response.status_code}")
    if "Еще не готово расписание" in response.text:
        raise MospolytechError("Расписание для группы ещё не опубликовано")
    try:
        payload = response.json()
    except ValueError as exc:
        raise MospolytechError("Сервис расписания вернул не JSON") from exc
    if not isinstance(payload, dict):
        raise MospolytechError("Сервис расписания вернул неожиданный формат")
    if payload.get("status") != "ok" or not isinstance(payload.get("grid"), dict):
        message = payload.get("message") or "нет данных"
        raise MospolytechError(f"Расписание недоступно: {message}")
    return payload


def _parse_date(raw: str) -> date:
    return date.fromisoformat(raw.strip())


def _parse_clock(raw: str) -> time:
    hours, minutes = raw.split(":")
    return time(int(hours), int(minutes))


def _room(lesson: dict) -> str | None:
    rooms = [str(room).strip() for room in lesson.get("shortRooms") or [] if str(room).strip()]
    if rooms:
        return ", ".join(rooms)
    # В аудиториях может лежать ссылка на вебинар — сохраняем как текст.
    location = str(lesson.get("location") or "").strip()
    location = re.sub(r"<[^>]+>", "", location).strip()
    return location or None


def _week_matches(lesson: dict, day: date) -> bool:
    marker = str(lesson.get("week") or "").strip()
    if marker not in {"1", "2"}:
        return True
    return day.isocalendar().week % 2 == int(marker) % 2


def schedule_bounds(payload: dict) -> tuple[date, date]:
    try:
        grid = payload.get("grid")
        if payload.get("status") != "ok" or not isinstance(grid, dict) or not grid:
            raise ValueError("invalid schedule grid")
        group = payload["group"]
        first, last = _parse_date(group["dateFrom"]), _parse_date(group["dateTo"])
        if first > last:
            raise ValueError("invalid schedule dates")
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise MospolytechError("Некорректные границы расписания группы") from exc
    return first, last


def parse_schedule(payload: dict, start: date, end: date, *, allow_empty: bool = False) -> list[dict]:
    """Разворачивает сетку «день недели × слот» в конкретные занятия по датам."""
    semester_from, semester_to = schedule_bounds(payload)
    group = payload["group"]
    first = max(start, semester_from)
    last = min(end, semester_to)
    if first > last:
        raise MospolytechError("В выбранном периоде у группы нет занятий")

    sections = TIME_SECTIONS["evening" if int(group.get("evening") or 0) else "morning"]
    grid = payload.get("grid") or {}
    sessions: list[dict] = []
    seen: set[tuple] = set()

    day = first
    while day <= last:
        if day.weekday() < 6:  # сервис отдаёт только Пн–Сб
            day_slots = grid.get(str(day.isoweekday())) or {}
            for index, clock in enumerate(sections, start=1):
                for lesson in day_slots.get(str(index)) or []:
                    if not lesson.get("sbj"):
                        continue
                    if not (_parse_date(lesson["df"]) <= day <= _parse_date(lesson["dt"])):
                        continue
                    if not _week_matches(lesson, day):
                        continue
                    start_at = to_utc_naive(
                        datetime.combine(day, _parse_clock(clock[0]), tzinfo=PUBLIC_TZ)
                    )
                    end_at = to_utc_naive(
                        datetime.combine(day, _parse_clock(clock[1]), tzinfo=PUBLIC_TZ)
                    )
                    subject = str(lesson["sbj"]).strip()
                    kind = str(lesson.get("type") or "").strip() or None
                    key = (subject, start_at, kind)
                    if key in seen:
                        continue
                    seen.add(key)
                    sessions.append(
                        {
                            "subject": subject,
                            "start_at": start_at,
                            "end_at": end_at,
                            "room": _room(lesson),
                            "kind": kind,
                            "source_version": f"dmami:{group.get('title', '')}:{day.isoformat()}",
                        }
                    )
        day += timedelta(days=1)

    if not sessions and not allow_empty:
        raise MospolytechError("В выбранном периоде занятий не найдено")
    return sessions


def ensure_group(db: Session, code: str) -> StudentGroup:
    group = db.scalar(select(StudentGroup).where(StudentGroup.code == code))
    if group is None:
        group = StudentGroup(id=f"group_{code.replace('-', '_')}", code=code)
        db.add(group)
        db.flush()
    return group


def sync_group(db: Session, group_code: str, start: date, end: date) -> dict:
    payload = fetch_schedule(group_code)
    return store_schedule(db, group_code, payload, start, end)


def store_schedule(db: Session, group_code: str, payload: dict, start: date, end: date) -> dict:
    official_first, official_last = schedule_bounds(payload)
    sessions = parse_schedule(payload, start, end, allow_empty=True)
    group = ensure_group(db, group_code)
    db.refresh(group, with_for_update=True)
    group.synced_at = utcnow()
    group.schedule_source = f"{settings.dmami_base_url} ({group_code})"
    db.flush()

    start_dt, _ = day_bounds_msk(start)
    _, end_dt = day_bounds_msk(end)
    existing = db.scalars(
        select(ClassSession).where(
            ClassSession.group_id == group.id,
            ClassSession.start_at >= start_dt,
            ClassSession.start_at < end_dt,
        )
    ).all()
    replaced = len(existing)
    for session in existing:
        db.delete(session)
    db.flush()

    for item in sessions:
        db.add(ClassSession(group_id=group.id, **item))

    db.merge(ScheduleCoverage(group_id=group.id, first=max(start, official_first),
                              last=min(end, official_last), source=group.schedule_source,
                              complete=start <= official_first and official_last <= end))
    db.commit()
    return {"group": group, "created": len(sessions), "replaced": replaced, "source": "rasp.dmami.ru"}


def load_groups(db: Session) -> int:
    """Заполняет справочник групп реальным списком вуза (идемпотентно)."""
    codes = fetch_group_codes()
    existing = {code for (code,) in db.execute(select(StudentGroup.code)).all()}
    added = 0
    for code in codes:
        if code in existing:
            continue
        db.add(StudentGroup(id=f"group_{code.replace('-', '_')}", code=code))
        added += 1
    if added:
        db.commit()
    return added
