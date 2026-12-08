from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from threading import Event as StopEvent

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import settings
from app.main import app
from app.models import CAMPUS_FEED_KIND, CITY_FEED_KIND, AuditLog, Event, ImportJob
from app.services.agenda import _record, publish_events, publish_projects
from app.timeutil import PUBLIC_TZ, to_utc_naive

NOW = datetime(2026, 11, 18, 14, tzinfo=PUBLIC_TZ)
START = NOW + timedelta(days=1)


@dataclass
class Item:
    title: str = "Обзор московских площадок"
    source_url: str = "https://www.mos.ru/afisha/example"
    start_at: datetime = START
    end_at: datetime | None = None
    location: str | None = "Москва, зал 1"
    description: str | None = None
    registration_url: str | None = None
    category: str | None = "Экскурсии"
    external_id: str | None = "event-1"
    all_day: bool = False
    status: str = "published"


@dataclass
class Feed:
    events: list[Item]
    source: str = "test_city"
    label: str = "Тестовая афиша"
    error: str | None = None


def test_auto_publication_updates_in_place_and_honors_editor(client, db, editor):
    feed = Feed([Item(registration_url="javascript:alert(1)")])
    assert publish_events(db, feed, CITY_FEED_KIND, NOW) == {"added": 1, "updated": 0, "skipped": 0}
    db.commit()
    args = {"from": "2026-11-18", "to": "2026-11-23", "scope": "city", "category": "Экскурсии"}
    card, = client.get("/api/events", params=args).json()
    assert card["scope"] == "city" and card["status"] == "published"
    assert card["source"]["url"] == feed.events[0].source_url
    assert card["occurrences"][0]["start_at"] == START.isoformat()
    assert card["occurrences"][0]["end_at"] is None
    assert card["registration_url"] is None
    assert card["certificate"]["status"] == "unknown"
    assert client.get("/api/events", params={**args, "scope": "campus"}).json() == []

    feed.events = [replace(feed.events[0], start_at=START + timedelta(hours=2))]
    assert publish_events(db, feed, CITY_FEED_KIND, NOW)["updated"] == 1
    db.commit()
    updated, = client.get("/api/events", params=args).json()
    assert updated["id"] == card["id"]
    assert updated["occurrences"][0]["start_at"].startswith("2026-11-19T16:00")
    assert publish_events(db, feed, CITY_FEED_KIND, NOW)["skipped"] == 1
    db.commit()

    event_id = card["id"]
    assert client.patch(f"/api/admin/events/{event_id}", json={"status": "cancelled"}).status_code == 200
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "event.update")) == 1
    feed.events[0].title = "Не затереть ручную отмену"
    assert publish_events(db, feed, CITY_FEED_KIND, NOW)["skipped"] == 1
    db.commit()
    assert client.get(f"/api/events/{event_id}").json()["status"] == "cancelled"


def test_no_duplicate_fabricated_or_past_event_and_all_day_support(client, db):
    midnight = NOW.replace(hour=0)
    feed = Feed([
        Item(title="Без точного времени", start_at=midnight, all_day=True),
        Item(title="Прошедшее событие", external_id="past", start_at=NOW - timedelta(minutes=1)),
        Item(title="Нет часового пояса", external_id="naive", start_at=START.replace(tzinfo=None)),
        Item(title="Плохая ссылка", external_id="url", source_url="javascript:alert(1)"),
    ])
    assert publish_events(db, feed, CAMPUS_FEED_KIND, NOW)["added"] == 1
    db.commit()
    feed.source = "repost"
    assert publish_events(db, feed, CITY_FEED_KIND, NOW)["added"] == 0
    db.commit()
    card, = client.get("/api/events", params={"from": "2026-11-18", "to": "2026-11-18"}).json()
    assert card["scope"] == "campus" and card["occurrences"][0]["all_day"] is True
    text = client.get(f"/api/events/{card['id']}/calendar.ics").text
    assert "DTSTART;VALUE=DATE:20261118" in text
    assert db.scalar(select(func.count()).select_from(Event)) == 1


@dataclass
class Project:
    title: str
    external_id: str
    source_url: str = "https://projects.mospolytech.ru/catalog-example"
    description: str | None = None
    category: str | None = None
    application_url: str | None = None


@dataclass
class ProjectFeed:
    projects: list[Project]
    source: str = "campus_projects"
    label: str = "Мосполитех"
    partial: bool = False
    error: str | None = None


def test_projects_are_searchable_without_fake_calendar_dates(client, db, monkeypatch):
    monkeypatch.setattr("app.api.public.utcnow", lambda: to_utc_naive(NOW))
    feed = ProjectFeed([Project("Новый проект", "new"), Project("Старый проект", "old")])
    assert publish_projects(db, feed, NOW)["added"] == 2
    db.commit()
    assert len(client.get("/api/projects", params={"q": "ПРОЕКТ"}).json()) == 2
    assert db.scalar(select(func.count()).select_from(Event)) == 0
    part = ProjectFeed([Project("Новый проект", "new")], partial=True)
    publish_projects(db, part, NOW)
    db.commit()
    assert len(client.get("/api/projects").json()) == 2
    publish_projects(db, replace(part, partial=False), NOW)
    db.commit()
    assert [row["title"] for row in client.get("/api/projects").json()] == ["Новый проект"]
    monkeypatch.setattr("app.api.public.utcnow", lambda: to_utc_naive(NOW + timedelta(days=15)))
    assert client.get("/api/projects").json() == []


def test_error_does_not_invoke_publisher_and_dry_run_leaves_no_writes(db):
    def unexpected(_db):
        raise AssertionError("unexpected publish")

    assert not _record(Feed([], error="503"), unexpected, NOW.replace(tzinfo=None), dry_run=False)
    assert _record(Feed([Item()]), unexpected, NOW.replace(tzinfo=None), dry_run=True)
    job = db.scalar(select(ImportJob))
    assert job.status == "failed" and job.error == "503"
    assert db.scalar(select(func.count()).select_from(Event)) == 0


def test_lifespan_runs_first_sync_without_http_trigger(monkeypatch, db):
    called = StopEvent()
    scheduled = []

    def fake_sync(*, stop):
        scheduled.append(stop)
        called.set()
        return 1

    monkeypatch.setattr(settings, "agenda_auto_sync", True)
    monkeypatch.setattr("app.main.sync_agenda", fake_sync)
    with TestClient(app):
        assert called.wait(2)
        assert not scheduled[0].is_set()
    assert scheduled[0].is_set()
