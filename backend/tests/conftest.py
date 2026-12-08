"""Общие фикстуры тестов: отдельная БД, клиент, помощники для данных."""
from __future__ import annotations

import os
import tempfile
from datetime import date, datetime, time
from pathlib import Path

TMP_DIR = Path(tempfile.mkdtemp(prefix="campus-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TMP_DIR / 'test.db').as_posix()}"
os.environ["DEMO_DATA_ENABLED"] = "false"
os.environ["BOOTSTRAP_REFERENCE_DATA"] = "false"
os.environ["SCHEDULE_PROVIDER"] = "fixture"
os.environ["SCHEDULE_AUTO_SYNC"] = "false"
os.environ["AGENDA_AUTO_SYNC"] = "false"
os.environ["LLM_API_KEY"] = ""
os.environ["VK_TOKEN"] = ""
os.environ["SEED_ADMIN_LOGIN"] = "editor"
os.environ["SEED_ADMIN_PASSWORD"] = "campus-editor-2026"
os.environ["SEED_ADMIN_ROLE"] = "admin"
os.environ["COOKIE_SECURE"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import ClassSession, Event, EventOccurrence, ScheduleCoverage, Source, StudentGroup  # noqa: E402
from app.models import new_id  # noqa: E402
from app.timeutil import PUBLIC_TZ, to_utc_naive  # noqa: E402

EDITOR_LOGIN = "editor"
EDITOR_PASSWORD = "campus-editor-2026"


@pytest.fixture()
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def editor(client):
    response = client.post(
        "/api/admin/login", json={"login": EDITOR_LOGIN, "password": EDITOR_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return response.json()["user"]


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return to_utc_naive(datetime.combine(day, time(hour, minute), tzinfo=PUBLIC_TZ))


def make_group(db, code: str = "261-338", *, synced: bool = True,
               coverage: tuple[date, date] | None = None) -> StudentGroup:
    group = StudentGroup(
        id=f"group_{code.replace('-', '_')}",
        code=code,
        faculty="Факультет информационных технологий",
        schedule_source="fixtures/test.csv",
    )
    if synced:
        from app.timeutil import utcnow

        group.synced_at = utcnow()
    db.add(group)
    if coverage:
        db.flush()
        db.add(ScheduleCoverage(group_id=group.id, first=coverage[0], last=coverage[1], source=group.schedule_source))
    db.commit()
    db.refresh(group)
    return group


def make_classes(db, group: StudentGroup, items: list[tuple[str, date, int, int, int, int]]) -> list[ClassSession]:
    sessions = []
    for subject, day, sh, sm, eh, em in items:
        session = ClassSession(
            group_id=group.id,
            subject=subject,
            start_at=at(day, sh, sm),
            end_at=at(day, eh, em),
            room="А-101",
            kind="Практика",
            source_version="test",
        )
        db.add(session)
        sessions.append(session)
    db.commit()
    return sessions


def make_event(
    db,
    *,
    title: str = "Тестовое событие",
    start: datetime | None = None,
    end: datetime | None = None,
    time_unknown: bool = False,
    status: str = "published",
    is_demo: bool = False,
) -> Event:
    source = Source(
        id=new_id("src"),
        kind="fixture",
        checksum=new_id("chk"),
        raw_text="Тестовая публикация",
        retrieved_at=start or at(date(2026, 11, 16), 9, 0),
        is_demo=is_demo,
    )
    db.add(source)
    db.flush()
    event = Event(
        title=title,
        summary="Краткое описание",
        location="А-101",
        status=status,
        source_id=source.id,
        is_demo=is_demo,
    )
    db.add(event)
    db.flush()
    db.add(
        EventOccurrence(
            event_id=event.id,
            start_at=start,
            end_at=end,
            time_unknown=time_unknown or start is None,
        )
    )
    db.commit()
    db.refresh(event)
    return event
