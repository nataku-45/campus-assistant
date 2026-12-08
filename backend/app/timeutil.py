"""Работа со временем: в БД храним naive UTC, наружу отдаём Europe/Moscow."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .config import settings

PUBLIC_TZ = ZoneInfo(settings.public_timezone)


def utcnow() -> datetime:
    """Текущее время в UTC без tzinfo (так его хранит SQLite и DateTime(timezone=False))."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_utc_naive(value: datetime) -> datetime:
    """Приводит aware-datetime к naive UTC; naive считаем уже UTC."""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def to_public(value: datetime | None) -> datetime | None:
    """Naive UTC из БД -> aware datetime в московском поясе."""
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).astimezone(PUBLIC_TZ)


def iso(value: datetime | None) -> str | None:
    public = to_public(value)
    return public.isoformat() if public else None


def parse_iso_datetime(raw: str | None, *, default_tz: ZoneInfo | None = None) -> datetime | None:
    """Парсит ISO-8601. Строку без пояса трактуем как локальное время кампуса."""
    if not raw:
        return None
    text = raw.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=default_tz or PUBLIC_TZ)
    return to_utc_naive(parsed)


def day_bounds_msk(day: date) -> tuple[datetime, datetime]:
    """Границы суток по Москве в naive UTC."""
    start = datetime.combine(day, time.min, tzinfo=PUBLIC_TZ)
    end = start + timedelta(days=1)
    return to_utc_naive(start), to_utc_naive(end)


def moscow_date(value: datetime) -> date:
    return to_public(value).date()  # type: ignore[union-attr]
