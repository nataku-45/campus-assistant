"""Pydantic-схемы и сериализация ответов API."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from .models import (
    CITY_FEED_KIND,
    AuditLog,
    CertificatePolicy,
    ClassSession,
    Event,
    EventDraft,
    EventOccurrence,
    ImportJob,
    Organization,
    Source,
    StudentGroup,
)
from .timeutil import iso

CertificateStatus = Literal["confirmed_yes", "confirmed_no", "unknown"]
DraftStatus = Literal["new", "needs_review", "approved", "rejected"]
EventStatus = Literal["draft", "published", "postponed", "cancelled", "archived"]
EventScope = Literal["campus", "city"]


# --------------------------------------------------------------------------- #
# Публичные ответы
# --------------------------------------------------------------------------- #
class SourceRef(BaseModel):
    id: str
    kind: str
    url: str | None = None
    retrieved_at: str | None = None
    published_at: str | None = None


class OrganizationRef(BaseModel):
    id: str
    name: str
    category: str | None = None


class OrganizationOut(BaseModel):
    id: str
    name: str
    category: str | None = None
    description: str | None = None
    contact_url: str | None = None
    telegram_url: str | None = None
    join_info: str | None = None
    source_url: str | None = None
    verified_at: str | None = None
    events_count: int = 0
    events: list["EventOut"] = Field(default_factory=list)


class PartnerOut(BaseModel):
    id: str
    name: str
    role: str | None = None
    url: str | None = None
    status: str = "работает"
    is_broken: bool = False
    verified_at: str | None = None


class CampusProjectOut(BaseModel):
    id: str
    title: str
    source_url: str
    label: str
    description: str | None = None
    category: str | None = None
    application_url: str | None = None
    checked_at: str | None = None


class CertificateOut(BaseModel):
    status: CertificateStatus = "unknown"
    eligibility: str | None = None
    issuer: str | None = None
    verified_at: str | None = None
    note: str | None = None


class OccurrenceOut(BaseModel):
    id: str
    start_at: str | None = None
    end_at: str | None = None
    all_day: bool = False
    time_unknown: bool = False
    timezone: str = "Europe/Moscow"


class EventOut(BaseModel):
    id: str
    title: str
    summary: str | None = None
    description: str | None = None
    format: str | None = None
    location: str | None = None
    registration_url: str | None = None
    status: EventStatus
    scope: EventScope = "campus"
    is_demo: bool = False
    updated_at: str | None = None
    organization: OrganizationRef | None = None
    source: SourceRef | None = None
    certificate: CertificateOut = Field(default_factory=CertificateOut)
    occurrences: list[OccurrenceOut] = Field(default_factory=list)


class EventPageOut(BaseModel):
    items: list[EventOut]
    total: int
    categories: list[str]


class GroupOut(BaseModel):
    id: str
    code: str
    faculty: str | None = None
    schedule_synced_at: str | None = None


class ClassOut(BaseModel):
    id: str
    subject: str
    start_at: str
    end_at: str
    room: str | None = None
    kind: str | None = None


class ScheduleOut(BaseModel):
    group: GroupOut
    classes: list[ClassOut]
    synced_at: str | None = None
    source: str | None = None
    state: Literal["ready", "unavailable", "stale", "outside_coverage"] = "unavailable"
    coverage_from: date | None = None
    coverage_to: date | None = None


class OverlapOut(BaseModel):
    class_id: str
    subject: str
    room: str | None = None
    start_at: str
    end_at: str
    overlap_minutes: int
    kind: str | None = None
    gap_minutes: int | None = None


class ConflictOut(BaseModel):
    event_id: str
    group_id: str | None = None
    state: Literal["conflict", "no_conflict", "cannot_check"]
    overlaps: list[OverlapOut] = Field(default_factory=list)
    schedule_synced_at: str | None = None
    schedule_state: Literal["ready", "unavailable", "stale", "outside_coverage"] | None = None
    coverage_from: date | None = None
    coverage_to: date | None = None
    message: str
    estimated_end: bool = False
    assumed_duration_minutes: int | None = None


class HealthOut(BaseModel):
    status: str
    database: str
    ai_configured: bool
    demo_data: bool


# --------------------------------------------------------------------------- #
# Административные ответы
# --------------------------------------------------------------------------- #
class DraftOut(BaseModel):
    id: str
    status: DraftStatus
    source_id: str
    source: SourceRef
    extraction: dict[str, Any]
    confidence_flags: list[str] = Field(default_factory=list)
    manually_edited: bool = False
    review_note: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    source_text: str | None = None
    image_url: str | None = None
    deduplicated: bool = False


class EditorOut(BaseModel):
    id: str
    login: str
    role: str


class ImportJobOut(BaseModel):
    id: str
    kind: str
    status: str
    source_id: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    retries: int = 0


class AuditOut(BaseModel):
    id: int
    actor_id: str | None = None
    actor_login: str | None = None
    action: str
    entity: str
    entity_id: str | None = None
    at: str | None = None
    after: dict[str, Any] | None = None


class TokenOut(BaseModel):
    user: EditorOut
    expires_in_hours: int


# --------------------------------------------------------------------------- #
# Запросы
# --------------------------------------------------------------------------- #
class LoginIn(BaseModel):
    login: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=6, max_length=200)


class ImportTextIn(BaseModel):
    text: str = Field(min_length=10, max_length=20000)
    url: str | None = Field(default=None, max_length=1000)
    published_at: str | None = None
    channel_id: str | None = None
    message_id: str | None = None
    is_demo: bool = False


class ImportUrlIn(BaseModel):
    url: str = Field(min_length=8, max_length=1000)


class DraftPatchIn(BaseModel):
    fields: dict[str, str | None]
    note: str | None = Field(default=None, max_length=2000)


class DraftRejectIn(BaseModel):
    note: str = Field(min_length=3, max_length=2000)


class CertificateIn(BaseModel):
    status: CertificateStatus
    eligibility: str | None = None
    issuer: str | None = None
    evidence_source_id: str | None = None
    note: str | None = Field(default=None, max_length=2000)


class EventPatchIn(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=300)
    summary: str | None = None
    description: str | None = None
    format: str | None = None
    location: str | None = None
    registration_url: str | None = None
    status: EventStatus | None = None
    start_at: str | None = None
    end_at: str | None = None
    time_unknown: bool | None = None


class ScheduleSyncIn(BaseModel):
    group_code: str | None = Field(default=None, max_length=40)
    # dmami — открытый сервис расписания вуза; fixture — локальный CSV из fixtures/
    provider: Literal["dmami", "fixture"] = "dmami"
    # "fixture" — встроенный демонстрационный файл, либо путь внутри fixtures/
    source_file: str | None = Field(default=None, max_length=200)


# --------------------------------------------------------------------------- #
# Сериализация
# --------------------------------------------------------------------------- #
def source_ref(source: Source | None) -> SourceRef | None:
    if not source:
        return None
    return SourceRef(
        id=source.id,
        kind=source.kind,
        url=source.url,
        retrieved_at=iso(source.retrieved_at),
        published_at=iso(source.published_at),
    )


def organization_ref(org: Organization | None) -> OrganizationRef | None:
    if not org:
        return None
    return OrganizationRef(id=org.id, name=org.name, category=org.category)


def certificate_out(policy: CertificatePolicy | None) -> CertificateOut:
    if not policy:
        return CertificateOut()
    return CertificateOut(
        status=policy.status,  # type: ignore[arg-type]
        eligibility=policy.eligibility,
        issuer=policy.issuer,
        verified_at=iso(policy.verified_at),
        note=policy.note,
    )


def occurrence_out(occurrence: EventOccurrence) -> OccurrenceOut:
    return OccurrenceOut(
        id=occurrence.id,
        start_at=iso(occurrence.start_at),
        end_at=iso(occurrence.end_at),
        all_day=occurrence.all_day,
        time_unknown=occurrence.time_unknown,
        timezone=occurrence.timezone,
    )


def event_out(event: Event, *, include_description: bool = True) -> EventOut:
    return EventOut(
        id=event.id,
        title=event.title,
        summary=event.summary,
        description=event.description if include_description else None,
        format=event.format,
        location=event.location,
        registration_url=event.registration_url,
        status=event.status,  # type: ignore[arg-type]
        scope="city" if event.source and event.source.kind == CITY_FEED_KIND else "campus",
        is_demo=event.is_demo,
        updated_at=iso(event.updated_at),
        organization=organization_ref(event.organization),
        source=source_ref(event.source),
        certificate=certificate_out(event.certificate),
        occurrences=[occurrence_out(o) for o in event.occurrences],
    )


def group_out(group: StudentGroup) -> GroupOut:
    return GroupOut(
        id=group.id,
        code=group.code,
        faculty=group.faculty,
        schedule_synced_at=iso(group.synced_at),
    )


def class_out(session: ClassSession) -> ClassOut:
    return ClassOut(
        id=session.id,
        subject=session.subject,
        start_at=iso(session.start_at) or "",
        end_at=iso(session.end_at) or "",
        room=session.room,
        kind=session.kind,
    )


def draft_out(draft: EventDraft, *, include_source_text: bool = True) -> DraftOut:
    return DraftOut(
        id=draft.id,
        status=draft.status,  # type: ignore[arg-type]
        source_id=draft.source_id,
        source=source_ref(draft.source) or SourceRef(id=draft.source_id, kind="unknown"),
        extraction=draft.extraction_json or {},
        confidence_flags=list(draft.confidence_flags or []),
        manually_edited=draft.manually_edited,
        review_note=draft.review_note,
        created_at=iso(draft.created_at),
        updated_at=iso(draft.updated_at),
        source_text=draft.source.raw_text if (include_source_text and draft.source) else None,
        image_url=f"/api/admin/sources/{draft.source_id}/image" if draft.source and draft.source.image_path else None,
    )


def import_job_out(job: ImportJob) -> ImportJobOut:
    return ImportJobOut(
        id=job.id,
        kind=job.kind,
        status=job.status,
        source_id=job.source_id,
        started_at=iso(job.started_at),
        finished_at=iso(job.finished_at),
        error=job.error,
        retries=job.retries,
    )


def audit_out(entry: AuditLog, login: str | None = None) -> AuditOut:
    return AuditOut(
        id=entry.id,
        actor_id=entry.actor_id,
        actor_login=login,
        action=entry.action,
        entity=entry.entity,
        entity_id=entry.entity_id,
        at=iso(entry.at),
        after=entry.after,
    )


def parse_datetime_field(raw: str | None) -> datetime | None:
    from .timeutil import parse_iso_datetime

    return parse_iso_datetime(raw)


OrganizationOut.model_rebuild()
