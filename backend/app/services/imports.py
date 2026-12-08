"""Сохранение первоисточников, дедупликация и превращение черновика в событие."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Event, EventDraft, EventOccurrence, Organization, Source
from ..models import new_id
from ..timeutil import parse_iso_datetime

MEDIA_DIR = settings.media_dir

SUPPORTED_FIELDS = (
    "title",
    "start_at",
    "end_at",
    "registration_deadline",
    "location",
    "organizer",
    "eligibility",
    "certificate_mentioned_in_source",
    "format",
    "registration_url",
    "summary",
)


def ensure_media_dir() -> Path:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    return MEDIA_DIR


def resolve_media_path(stored: str) -> Path | None:
    prefix, sep, relative = stored.partition("/")
    if prefix != "media" or not sep or not relative:
        return None
    root = MEDIA_DIR.resolve()
    path = (root / relative).resolve()
    return path if root in path.parents else None


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    collapsed = re.sub(r"[ \t]+\n", "\n", text.replace("\r\n", "\n"))
    return re.sub(r"\n{3,}", "\n\n", collapsed).strip()


def checksum_for(text: str | None, image_bytes: bytes | None = None) -> str:
    digest = hashlib.sha256()
    digest.update(normalize_text(text).encode("utf-8"))
    digest.update(b"\x00")
    if image_bytes:
        digest.update(image_bytes)
    return digest.hexdigest()


def store_source(
    db: Session,
    *,
    kind: str,
    raw_text: str | None = None,
    url: str | None = None,
    published_at: datetime | None = None,
    channel_id: str | None = None,
    message_id: str | None = None,
    image_bytes: bytes | None = None,
    image_ext: str = ".png",
    is_demo: bool = False,
) -> tuple[Source, bool]:
    """Возвращает (источник, создан_ли_новый). Повторный импорт не дублирует запись."""
    checksum = checksum_for(raw_text, image_bytes)
    existing = db.scalar(select(Source).where(Source.checksum == checksum))
    if existing is not None:
        return existing, False

    source_id = new_id("src")
    image_path: str | None = None
    if image_bytes:
        ensure_media_dir()
        safe_ext = image_ext if image_ext in {".png", ".jpg", ".jpeg", ".webp"} else ".png"
        file_path = MEDIA_DIR / f"{source_id}{safe_ext}"
        file_path.write_bytes(image_bytes)
        image_path = f"media/{file_path.name}"

    source = Source(
        id=source_id,
        kind=kind,
        url=url,
        channel_id=channel_id,
        message_id=message_id,
        published_at=published_at,
        checksum=checksum,
        raw_text=normalize_text(raw_text) or None,
        image_path=image_path,
        is_demo=is_demo,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source, True


def field_value(extraction: dict, name: str) -> str | None:
    raw = (extraction or {}).get(name)
    if isinstance(raw, dict):
        value = raw.get("value")
    else:
        value = raw
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def field_evidence(extraction: dict, name: str) -> str | None:
    raw = (extraction or {}).get(name)
    if isinstance(raw, dict):
        evidence = raw.get("evidence")
        return str(evidence).strip() if evidence else None
    return None


def create_draft(
    db: Session,
    *,
    source: Source,
    extraction: dict | None,
    flags: list[str] | None = None,
    status: str = "needs_review",
    note: str | None = None,
) -> EventDraft:
    draft = EventDraft(
        source_id=source.id,
        extraction_json=extraction or {},
        confidence_flags=list(flags or []),
        status=status,
        review_note=note,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


def validate_for_publish(extraction: dict) -> list[str]:
    """Что мешает опубликовать черновик. Возвращает список понятных причин."""
    errors: list[str] = []
    if not field_value(extraction, "title"):
        errors.append("Не заполнено название мероприятия")

    start_raw = field_value(extraction, "start_at")
    if not start_raw:
        errors.append("Не указано время начала (или отметьте «время уточняется»)")
    elif parse_iso_datetime(start_raw) is None:
        errors.append("Время начала не распознано как дата и время")

    end_raw = field_value(extraction, "end_at")
    if end_raw and parse_iso_datetime(end_raw) is None:
        errors.append("Время окончания не распознано как дата и время")

    if not field_value(extraction, "location"):
        errors.append("Не указано место проведения")

    summary = field_value(extraction, "summary")
    if summary and len(summary) > 800:
        errors.append("Краткое описание длиннее 800 символов")

    return errors


def _get_or_create_organization(db: Session, name: str | None) -> Organization | None:
    if not name:
        return None
    existing = db.scalar(select(Organization).where(Organization.name == name))
    if existing:
        return existing
    organization = Organization(name=name)
    db.add(organization)
    db.flush()
    return organization


def build_event_from_draft(db: Session, draft: EventDraft) -> Event:
    extraction = draft.extraction_json or {}
    source = draft.source
    title = field_value(extraction, "title") or "Без названия"
    start_raw = field_value(extraction, "start_at")
    end_raw = field_value(extraction, "end_at")
    start_at = parse_iso_datetime(start_raw)
    end_at = parse_iso_datetime(end_raw)
    time_unknown = start_at is None

    existing = db.scalar(
        select(Event).where(Event.source_id == draft.source_id, Event.title == title)
    )
    event = existing or Event(title=title, source_id=draft.source_id, status="published")
    event.title = title
    event.summary = field_value(extraction, "summary")
    event.location = field_value(extraction, "location")
    event.format = field_value(extraction, "format")
    event.registration_url = field_value(extraction, "registration_url")
    event.is_demo = bool(source and source.is_demo)
    event.organization = _get_or_create_organization(db, field_value(extraction, "organizer"))

    if existing is None:
        db.add(event)
        db.flush()
    else:
        event.version += 1
        for occurrence in list(event.occurrences):
            db.delete(occurrence)
        db.flush()

    db.add(
        EventOccurrence(
            event_id=event.id,
            start_at=start_at,
            end_at=end_at,
            time_unknown=time_unknown,
            all_day=False,
            version=event.version,
        )
    )

    certificate_mention = field_value(extraction, "certificate_mentioned_in_source")
    if event.certificate is None:
        from ..models import CertificatePolicy

        policy = CertificatePolicy(
            event_id=event.id,
            status="unknown",
            note="Источник упоминает справку — статус не подтверждён"
            if certificate_mention
            else None,
        )
        db.add(policy)

    db.commit()
    db.refresh(event)
    return event
