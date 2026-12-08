"""Модель данных: минимально необходимая по разделу 6 плана."""
from __future__ import annotations

import secrets
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .timeutil import utcnow


CAMPUS_FEED_KIND = "agenda_campus"
CITY_FEED_KIND = "agenda_city"


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(5)}"


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("org"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    contact_url: Mapped[str | None] = mapped_column(String(500))
    telegram_url: Mapped[str | None] = mapped_column(String(300))
    join_info: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(String(500))
    category: Mapped[str | None] = mapped_column(String(80))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    events: Mapped[list["Event"]] = relationship(back_populates="organization")


class Partner(Base):
    """Внешние проекты и партнёры из раздела 7 официального каталога.

    Они не входят в каталог объединений вуза, поэтому хранятся отдельно.
    """

    __tablename__ = "partners"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("prt"))
    name: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[str | None] = mapped_column(String(120))
    url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(160), default="работает")
    is_broken: Mapped[bool] = mapped_column(Boolean, default=False)
    source_url: Mapped[str | None] = mapped_column(String(500))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class CampusProject(Base):
    """An entry in the official current project catalog, not a calendar slot."""

    __tablename__ = "campus_projects"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    source: Mapped[str] = mapped_column(String(120), index=True)
    label: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(80))
    source_url: Mapped[str] = mapped_column(String(1000))
    application_url: Mapped[str | None] = mapped_column(String(1000))
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Source(Base):
    """Первоисточник: сохраняется в исходном виде, чтобы факт можно было проверить."""

    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint("checksum", name="uq_sources_checksum"),
        Index("ix_sources_url", "url"),
    )

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("src"))
    kind: Mapped[str] = mapped_column(String(20))  # post | poster | link | fixture
    url: Mapped[str | None] = mapped_column(String(1000))
    channel_id: Mapped[str | None] = mapped_column(String(120))
    message_id: Mapped[str | None] = mapped_column(String(120))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    checksum: Mapped[str] = mapped_column(String(64))
    raw_text: Mapped[str | None] = mapped_column(Text)
    image_path: Mapped[str | None] = mapped_column(String(500))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    drafts: Mapped[list["EventDraft"]] = relationship(back_populates="source")


class EventDraft(Base):
    __tablename__ = "event_drafts"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("drf"))
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"))
    extraction_json: Mapped[dict] = mapped_column(JSON, default=dict)
    confidence_flags: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new|needs_review|approved|rejected
    reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("editor_users.id"))
    review_note: Mapped[str | None] = mapped_column(Text)
    manually_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    source: Mapped[Source] = relationship(back_populates="drafts")


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_status", "status"),)

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("evt"))
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"))
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id"))
    title: Mapped[str] = mapped_column(String(300))
    summary: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    format: Mapped[str | None] = mapped_column(String(60))
    location: Mapped[str | None] = mapped_column(String(300))
    registration_url: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(20), default="published")
    # draft|published|postponed|cancelled|archived
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    organization: Mapped[Organization | None] = relationship(back_populates="events")
    source: Mapped[Source | None] = relationship()
    occurrences: Mapped[list["EventOccurrence"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", order_by="EventOccurrence.start_at"
    )
    certificate: Mapped["CertificatePolicy | None"] = relationship(
        back_populates="event", cascade="all, delete-orphan", uselist=False
    )


class EventOccurrence(Base):
    __tablename__ = "event_occurrences"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("occ"))
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    start_at: Mapped[datetime | None] = mapped_column(DateTime)
    end_at: Mapped[datetime | None] = mapped_column(DateTime)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Moscow")
    all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    time_unknown: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)

    event: Mapped[Event] = relationship(back_populates="occurrences")


class CertificatePolicy(Base):
    __tablename__ = "certificate_policies"
    __table_args__ = (UniqueConstraint("event_id", name="uq_certificate_event"),)

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("cert"))
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="unknown")  # confirmed_yes|confirmed_no|unknown
    eligibility: Mapped[str | None] = mapped_column(Text)
    issuer: Mapped[str | None] = mapped_column(String(300))
    evidence_source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id"))
    verified_by: Mapped[str | None] = mapped_column(ForeignKey("editor_users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    note: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    event: Mapped[Event] = relationship(back_populates="certificate")


class StudentGroup(Base):
    __tablename__ = "student_groups"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    faculty: Mapped[str | None] = mapped_column(String(200))
    schedule_source: Mapped[str | None] = mapped_column(String(300))
    synced_at: Mapped[datetime | None] = mapped_column(DateTime)


class ScheduleCoverage(Base):
    """Диапазон последней целостной выгрузки, включая дни без пар."""

    __tablename__ = "schedule_coverage"

    group_id: Mapped[str] = mapped_column(ForeignKey("student_groups.id", ondelete="CASCADE"), primary_key=True)
    first: Mapped[date] = mapped_column(Date)
    last: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(300))
    complete: Mapped[bool] = mapped_column(Boolean, default=True)


class ClassSession(Base):
    __tablename__ = "class_sessions"
    __table_args__ = (
        Index("ix_class_group_start", "group_id", "start_at"),
        UniqueConstraint("group_id", "subject", "start_at", "kind", name="uq_class_session"),
    )

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("cls"))
    group_id: Mapped[str] = mapped_column(ForeignKey("student_groups.id"))
    subject: Mapped[str] = mapped_column(String(300))
    start_at: Mapped[datetime] = mapped_column(DateTime)
    end_at: Mapped[datetime] = mapped_column(DateTime)
    room: Mapped[str | None] = mapped_column(String(120))
    kind: Mapped[str | None] = mapped_column(String(60))
    source_version: Mapped[str | None] = mapped_column(String(120))


class EditorUser(Base):
    __tablename__ = "editor_users"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("usr"))
    login: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20), default="editor")  # editor|admin
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EditorSession(Base):
    __tablename__ = "editor_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("editor_users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)

    user: Mapped[EditorUser] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("editor_users.id"))
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    before: Mapped[dict | None] = mapped_column(JSON)
    after: Mapped[dict | None] = mapped_column(JSON)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ImportJob(Base):
    __tablename__ = "import_jobs"

    id: Mapped[str] = mapped_column(String(48), primary_key=True, default=lambda: new_id("job"))
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id"))
    kind: Mapped[str] = mapped_column(String(30))  # text|poster|url|schedule
    status: Mapped[str] = mapped_column(String(30), default="queued")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    error: Mapped[str | None] = mapped_column(Text)
    retries: Mapped[int] = mapped_column(Integer, default=0)
