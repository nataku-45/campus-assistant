"""Fetch and publish only records from the configured, trusted agenda adapters."""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from threading import Event as StopEvent
from urllib.parse import urlsplit, urlunsplit

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..db import SessionLocal, init_db
from ..models import (
    CAMPUS_FEED_KIND, CITY_FEED_KIND, AuditLog, CampusProject, CertificatePolicy,
    Event, EventOccurrence, ImportJob, Organization, Source,
)
from ..timeutil import to_utc_naive, utcnow

log = logging.getLogger("uvicorn.error.agenda")


def _key(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def _text(value: str | None, limit: int) -> str | None:
    return (" ".join(value.split())[:limit] or None) if value else None


def _url(value: str | None) -> str | None:
    if not value or len(value) > 1000 or any(ord(ch) <= 32 or ch == "\\" for ch in value):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None:
            return None
        return urlunsplit(parsed)
    except ValueError:
        return None


def _identity_url(value: str) -> str:
    parsed = urlsplit(value)
    host = (parsed.hostname or "").removeprefix("www.")
    if host in {"m.vk.com", "vk.ru", "m.vk.ru"}:
        host = "vk.com"
    return urlunsplit(("", host, parsed.path.rstrip("/"), parsed.query, ""))


def _organization(db: Session, label: str, category: str | None) -> Organization:
    org_id = "agd_" + _key(label, category or "")[:32]
    org = db.get(Organization, org_id)
    if org is None:
        # A source/category label, not an invented organizer or an entry in the clubs directory.
        org = Organization(id=org_id, name=label, category=category)
        db.add(org)
    return org


def _match_text(value: str | None) -> str:
    return "".join(ch for ch in (value or "").casefold().replace("ё", "е") if ch.isalnum())


def publish_events(db: Session, feed, kind: str, now: datetime) -> dict[str, int]:
    """One transaction per source. Missing rows alone never mean cancellation."""
    stats = dict(added=0, updated=0, skipped=0)
    rows = db.scalars(
        select(Event).join(Source).where(Source.kind == kind, Source.channel_id == feed.source)
        .options(selectinload(Event.source), selectinload(Event.occurrences), selectinload(Event.certificate))
    ).all()
    by_key = {row.source.checksum: row for row in rows}
    cutoff = to_utc_naive(now)
    label = _text(feed.label, 200) or feed.source
    manual_updates = set(db.scalars(select(AuditLog.entity_id).where(
        AuditLog.entity == "event", AuditLog.action == "event.update", AuditLog.actor_id.is_not(None),
    )))
    for item in feed.events:
        url = _url(item.source_url)
        title = _text(item.title, 300)
        if not url or not title or item.start_at.utcoffset() is None:
            stats["skipped"] += 1
            continue
        start = to_utc_naive(item.start_at)
        end = to_utc_naive(item.end_at) if item.end_at and item.end_at.utcoffset() is not None else None
        end = end if end and end > start else None
        all_day = getattr(item, "all_day", False)
        status = getattr(item, "status", "published")
        last_moment = end or (start + timedelta(days=1) if all_day else start)
        if status not in {"published", "postponed", "cancelled"} or last_moment <= cutoff:
            stats["skipped"] += 1
            continue
        item_id = item.external_id or f"{_identity_url(url)}:{start.isoformat()}"
        checksum = _key(kind, feed.source, item_id)
        event = by_key.get(checksum)
        location = _text(item.location, 300)
        if event is None:
            # Compare same-date source links and exact normalized title+venue, including legacy events.
            candidates = db.scalars(
                select(Event).join(EventOccurrence).where(
                    EventOccurrence.start_at == start, Event.is_demo.is_(False), Event.status != "draft",
                ).options(selectinload(Event.source))
            ).unique()
            duplicate = any(
                bool((existing.source and existing.source.url and
                      _identity_url(existing.source.url) == _identity_url(url) and
                      (_match_text(existing.title) == _match_text(title) or
                       not existing.source.kind.startswith("agenda_")))
                     or (location and _match_text(existing.title) == _match_text(title) and
                         _match_text(existing.location) == _match_text(location)))
                for existing in candidates
            )
            if duplicate or status != "published":
                stats["skipped"] += 1
                continue
        description = _text(item.description, 1000)
        category = _text(item.category, 80)
        registration = _url(item.registration_url)
        snapshot = json.dumps({
            "title": title, "url": url, "start_at": item.start_at.isoformat(),
            "end_at": item.end_at.isoformat() if end else None, "all_day": all_day,
            "status": status, "location": location, "description": description,
            "registration_url": registration, "category": category, "label": label,
        }, ensure_ascii=False, sort_keys=True)
        if event is not None:
            event.source.retrieved_at = cutoff
            if event.id in manual_updates or event.status == "archived" or event.source.raw_text == snapshot:
                stats["skipped"] += 1
                continue
            event.version += 1
            stats["updated"] += 1
        else:
            event = Event(
                source=Source(kind=kind, checksum=checksum, channel_id=feed.source,
                              message_id=item_id[:120], retrieved_at=cutoff),
                certificate=CertificatePolicy(status="unknown"),
            )
            db.add(event)
            by_key[checksum] = event
            stats["added"] += 1
        event.source.url = url
        event.source.raw_text = snapshot
        event.organization = _organization(db, label, category)
        event.title, event.location, event.status = title, location, status
        event.description = description
        event.summary = description[:240] if description else None
        event.registration_url = registration
        event.updated_at = cutoff
        occurrence = event.occurrences[0] if event.occurrences else None
        if occurrence is None:
            event.occurrences.append(EventOccurrence(start_at=start, end_at=end, all_day=all_day))
        elif (occurrence.start_at, occurrence.end_at, occurrence.all_day) != (start, end, all_day):
            occurrence.start_at, occurrence.end_at, occurrence.all_day = start, end, all_day
            occurrence.version = event.version
            if event.certificate and event.certificate.status != "unknown":
                from .certificates import mark_for_recheck
                mark_for_recheck(db, event, None, "Источник изменил дату или время")
        db.flush()
    return stats


def publish_projects(db: Session, feed, now: datetime) -> dict[str, int]:
    """Only a complete non-empty snapshot supersedes a prior project catalog."""
    stats = dict(added=0, updated=0, skipped=0)
    seen = set()
    for item in feed.projects:
        url, title = _url(item.source_url), _text(item.title, 300)
        if not url or not title:
            stats["skipped"] += 1
            continue
        item_id = "prj_" + _key(feed.source, item.external_id or _identity_url(url))[:40]
        if item_id in seen:
            stats["skipped"] += 1
            continue
        seen.add(item_id)
        row = db.get(CampusProject, item_id)
        values = dict(title=title, source_url=url, label=_text(feed.label, 200) or feed.source,
                      category=_text(item.category, 80), description=_text(item.description, 600),
                      application_url=_url(item.application_url), active=True)
        if row is None:
            row = CampusProject(id=item_id, source=feed.source, **values)
            db.add(row)
            stats["added"] += 1
        elif any(getattr(row, key) != value for key, value in values.items()):
            for key, value in values.items():
                setattr(row, key, value)
            stats["updated"] += 1
        else:
            stats["skipped"] += 1
        row.checked_at = to_utc_naive(now)
    db.flush()
    if seen and not feed.error and not getattr(feed, "partial", False) and len(seen) == len(feed.projects):
        db.execute(update(CampusProject).where(CampusProject.source == feed.source,
                   CampusProject.active.is_(True), CampusProject.id.not_in(seen)).values(active=False))
    return stats


def _record(feed, publisher: Callable[[Session], dict[str, int]], started: datetime, *, dry_run: bool) -> bool:
    error = feed.error
    items = feed.projects if hasattr(feed, "projects") else feed.events
    stats = {}
    status = "failed" if error else "done"
    if not error or items:
        if dry_run:
            stats = {"parsed": len(items)}
        else:
            try:
                with SessionLocal.begin() as db:
                    stats = publisher(db)
            except Exception as exc:
                # Do not print third-party payloads, request URLs with credentials, or SQL parameters.
                error = f"publication failed ({type(exc).__name__})"
        if stats and error:
            status = "partial"
        elif error:
            status = "failed"
    if not dry_run:
        with SessionLocal.begin() as db:
            db.add(ImportJob(kind=f"agenda:{feed.source}"[:30], status=status,
                             started_at=started, finished_at=utcnow(), error=error))
    if error:
        log.warning("agenda source=%s status=%s counts=%s error=%s", feed.source, status, stats, error)
    else:
        log.info("agenda source=%s counts=%s", feed.source, stats)
    return status != "failed"


def sync_agenda(*, dry_run: bool = False, stop: StopEvent | None = None) -> int:
    from ..integrations.campus_events import fetch_campus_events, fetch_campus_projects
    from ..integrations.moscow_events import fetch_moscow_events

    now = datetime.now(timezone.utc)
    successes = 0
    with httpx.Client(timeout=httpx.Timeout(9, connect=5), max_redirects=4,
                      headers={"User-Agent": "CampusAssistant/1.0 (Moscow event calendar)"}) as client:
        adapters: Iterable[tuple[str, Callable]] = (
            (CAMPUS_FEED_KIND, lambda: fetch_campus_events(client, now, vk_token=settings.vk_token)),
            (CITY_FEED_KIND, lambda: fetch_moscow_events(client, now)),
            ("projects", lambda: fetch_campus_projects(client, now)),
        )
        for kind, fetch in adapters:
            if stop and stop.is_set():
                break
            started = utcnow()
            try:
                results = fetch()
                for feed in results:
                    if stop and stop.is_set():
                        return successes
                    if kind == "projects":
                        publish = lambda db: publish_projects(db, feed, now)
                    else:
                        publish = lambda db: publish_events(db, feed, kind, now)
                    successes += _record(feed, publish, started, dry_run=dry_run)
                    started = utcnow()
            except Exception as exc:
                log.error("agenda adapter=%s failed (%s)", kind, type(exc).__name__)
    return successes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Проверить или обновить автоматическую афишу Москвы")
    parser.add_argument("--dry-run", action="store_true", help="Проверить источники без записи в БД")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.dry_run:
        init_db()
    raise SystemExit(0 if sync_agenda(dry_run=args.dry_run) else 1)
