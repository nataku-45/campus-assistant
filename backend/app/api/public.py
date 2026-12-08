"""Публичное API: каталог, расписание, карточки, конфликты, health."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..db import get_db
from ..integrations import mospolytech
from ..integrations.timetable import list_groups as list_groups_db
from ..integrations.timetable import schedule_for
from ..models import CITY_FEED_KIND, CampusProject, Event, EventOccurrence, Organization, Partner, Source, StudentGroup
from ..ratelimit import public_limit
from ..schemas import (
    CampusProjectOut,
    ConflictOut,
    EventOut,
    EventPageOut,
    EventScope,
    GroupOut,
    HealthOut,
    OrganizationOut,
    PartnerOut,
    ScheduleOut,
    class_out,
    event_out,
    group_out,
)
from ..services.conflict import compute_conflict, conflict_payload
from ..services.schedule import load_schedule
from ..services.search import matches
from ..timeutil import PUBLIC_TZ, day_bounds_msk, iso, moscow_date, to_public, utcnow

router = APIRouter(prefix="/api", tags=["public"])

VISIBLE_STATUSES = ("published", "postponed", "cancelled")


def resolve_range(from_raw: str | None, to_raw: str | None) -> tuple[datetime, datetime]:
    """Диапазон по умолчанию — текущая неделя (пн–вс) по Москве."""
    today = datetime.now(PUBLIC_TZ).date()
    default_start = today - timedelta(days=today.weekday())
    try:
        start_day = date.fromisoformat(from_raw) if from_raw else default_start
        end_day = date.fromisoformat(to_raw) if to_raw else start_day + timedelta(days=6)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Даты должны быть в формате YYYY-MM-DD") from exc
    if end_day < start_day:
        raise HTTPException(status_code=422, detail="Дата окончания раньше даты начала")
    start_dt, _ = day_bounds_msk(start_day)
    if end_day == date.max:
        raise HTTPException(status_code=422, detail="Дата окончания вне допустимого диапазона")
    _, end_dt = day_bounds_msk(end_day)
    return start_dt, end_dt


def load_event(db: Session, event_id: str) -> Event:
    event = db.scalar(
        select(Event)
        .options(
            selectinload(Event.occurrences),
            selectinload(Event.organization),
            selectinload(Event.source),
            selectinload(Event.certificate),
        )
        .where(Event.id == event_id)
    )
    if event is None:
        raise HTTPException(status_code=404, detail="Мероприятие не найдено")
    return event


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)) -> HealthOut:
    try:
        db.execute(select(1))
        database = "ok"
    except Exception:  # noqa: BLE001 - health-check обязан отвечать всегда
        database = "error"
    return HealthOut(
        status="ok" if database == "ok" else "degraded",
        database=database,
        ai_configured=bool(settings.llm_api_key),
        demo_data=settings.demo_data_enabled,
    )


@router.get("/groups", response_model=list[GroupOut])
def groups(
    q: str | None = Query(default=None, max_length=40),
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> list[GroupOut]:
    found = list_groups_db(db, q)
    if not found and not q and settings.schedule_provider == "dmami":
        # Пустая база — подтягиваем реальный справочник групп вуза.
        try:
            mospolytech.load_groups(db)
        except mospolytech.MospolytechError:
            pass
        found = list_groups_db(db, q)
    return [group_out(group) for group in found]


@router.get("/groups/{group_id}/schedule", response_model=ScheduleOut)
def group_schedule(
    group_id: str,
    from_raw: str | None = Query(default=None, alias="from"),
    to_raw: str | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> ScheduleOut:
    group = db.get(StudentGroup, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Группа не найдена")
    start_dt, end_dt = resolve_range(from_raw, to_raw)

    schedule = load_schedule(db, group, moscow_date(start_dt), moscow_date(end_dt) - timedelta(days=1),
                             utcnow(), save_live=True)
    sessions = (schedule_for(db, group.id, start_dt, end_dt)
                if schedule.state in {"unavailable", "stale"} else schedule.classes)
    return ScheduleOut(
        group=group_out(group),
        classes=[class_out(session) for session in sessions],
        synced_at=iso(schedule.synced_at),
        source=schedule.source,
        state=schedule.state,
        coverage_from=schedule.first,
        coverage_to=schedule.last,
    )


def _event_query(db: Session, *, start_dt, end_dt, category, only_time_unknown):
    statement = select(Event).where(Event.status.in_(VISIBLE_STATUSES))
    if only_time_unknown:
        statement = statement.where(
            Event.id.in_(
                select(EventOccurrence.event_id).where(EventOccurrence.time_unknown.is_(True))
            )
        )
    else:
        # Полуоткрытый интервал [start, end). Если конец не указан, событие
        # относится только к неделе, в которую попадает его начало, и не
        # «размазывается» по всем последующим неделям.
        starts_in_range = and_(
            EventOccurrence.start_at >= start_dt,
            EventOccurrence.start_at < end_dt,
        )
        crosses_range = and_(
            EventOccurrence.start_at < end_dt,
            EventOccurrence.end_at.is_not(None),
            EventOccurrence.end_at > start_dt,
        )
        overlapping = select(EventOccurrence.event_id).where(
            EventOccurrence.time_unknown.is_(False),
            EventOccurrence.start_at.is_not(None),
            or_(starts_in_range, crosses_range),
        )
        statement = statement.where(Event.id.in_(overlapping))
    if category:
        statement = statement.join(Organization, isouter=True).where(
            Organization.category == category
        )
    return statement


@router.get("/events", response_model=list[EventOut])
def events(
    from_raw: str | None = Query(default=None, alias="from"),
    to_raw: str | None = Query(default=None, alias="to"),
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=80),
    scope: EventScope | None = Query(default=None),
    time_unknown: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> list[EventOut]:
    if time_unknown:
        start_dt = end_dt = datetime.min
    else:
        start_dt, end_dt = resolve_range(from_raw, to_raw)
    statement = _event_query(
        db,
        start_dt=start_dt,
        end_dt=end_dt,
        category=category,
        only_time_unknown=time_unknown,
    ).options(
        selectinload(Event.occurrences),
        selectinload(Event.organization),
        selectinload(Event.source),
        selectinload(Event.certificate),
    )
    is_city = Event.source.has(Source.kind == CITY_FEED_KIND)
    if scope is not None:
        statement = statement.where(is_city if scope == "city" else ~is_city)
    items = list(db.scalars(statement).unique().all())
    if q:
        items = [
            event
            for event in items
            if matches(q, event.title, event.summary, event.location)
        ]

    def sort_key(event: Event):
        known = [o.start_at for o in event.occurrences if o.start_at and not o.time_unknown]
        return (event.source is not None and event.source.kind == CITY_FEED_KIND,
                min(known) if known else datetime.max, event.title)

    items.sort(key=sort_key)
    return [event_out(event, include_description=False) for event in items]


@router.get("/events/page", response_model=EventPageOut)
def events_page(
    from_raw: str | None = Query(default=None, alias="from"),
    to_raw: str | None = Query(default=None, alias="to"),
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=80),
    scope: EventScope | None = Query(default=None),
    include_undated: bool = False,
    upcoming: bool = False,
    limit: int = Query(default=30, ge=1, le=60),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> EventPageOut:
    start, end = resolve_range(from_raw, to_raw)
    occurrence = EventOccurrence
    dated = select(occurrence.event_id, func.min(occurrence.start_at).label("first")).where(
        occurrence.time_unknown.is_(False),
        occurrence.start_at < end,
        or_(occurrence.start_at >= start, occurrence.end_at > start),
    )
    if upcoming:
        now = utcnow()
        today, _ = day_bounds_msk(moscow_date(now))
        dated = dated.where(or_(occurrence.end_at > now, occurrence.start_at >= now,
                               and_(occurrence.all_day.is_(True), occurrence.end_at.is_(None),
                                    occurrence.start_at >= today)))
    dated = dated.group_by(occurrence.event_id).subquery()
    is_city = Event.source.has(Source.kind == CITY_FEED_KIND)
    undated = and_(~is_city, Event.occurrences.any(occurrence.time_unknown.is_(True)))
    visible = or_(dated.c.first.is_not(None), undated) if include_undated else dated.c.first.is_not(None)
    catalog = (select(Event.id, Organization.category).select_from(Event)
               .outerjoin(Organization, Organization.id == Event.organization_id)
               .outerjoin(dated, dated.c.event_id == Event.id)
               .where(Event.status.in_(VISIBLE_STATUSES), visible)
               .order_by(dated.c.first.is_(None), dated.c.first, Event.title, Event.id))
    if scope is not None:
        catalog = catalog.where(is_city if scope == "city" else ~is_city)
    if not settings.demo_data_enabled:
        catalog = catalog.where(Event.is_demo.is_(False))
    if q and q.strip():
        # Unicode casefold works in both SQLite and PostgreSQL. Read only search
        # fields, then hydrate the requested page rather than every matching event.
        index = db.execute(catalog.add_columns(Event.title, Event.summary, Event.location, Event.description))
        rows = [(row.id, row.category) for row in index
                if matches(q, row.title, row.summary, row.location, row.description)]
    else:
        rows = list(db.execute(catalog))

    categories = sorted({value for _, value in rows if value}, key=str.casefold)
    ids = [event_id for event_id, value in rows if not category or value == category]
    page_ids = ids[offset:offset + limit]
    items = db.scalars(select(Event).where(Event.id.in_(page_ids)).options(
        selectinload(Event.occurrences), selectinload(Event.organization),
        selectinload(Event.source), selectinload(Event.certificate),
    )) if page_ids else []
    by_id = {event.id: event_out(event, include_description=False) for event in items}
    return EventPageOut(items=[by_id[event_id] for event_id in page_ids if event_id in by_id],
                        total=len(ids), categories=categories)


@router.get("/events/{event_id}", response_model=EventOut)
def event_detail(
    event_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> EventOut:
    event = load_event(db, event_id)
    if event.status not in VISIBLE_STATUSES:
        raise HTTPException(status_code=404, detail="Мероприятие не найдено")
    return event_out(event)


def select_occurrence(event: Event, occurrence_id: str | None) -> EventOccurrence | None:
    if occurrence_id is None:
        return None
    match = next((item for item in event.occurrences if item.id == occurrence_id), None)
    if match is None:
        raise HTTPException(status_code=404, detail="Сеанс не найден")
    return match


def _ics_escape(value: str | None) -> str:
    if not value:
        return ""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


@router.get("/events/{event_id}/calendar.ics")
def event_ics(
    event_id: str,
    occurrence_id: str | None = Query(default=None, max_length=48),
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> Response:
    event = load_event(db, event_id)
    if event.status not in VISIBLE_STATUSES:
        raise HTTPException(status_code=404, detail="Мероприятие не найдено")
    occurrence = select_occurrence(event, occurrence_id)
    if occurrence is None:
        occurrence = next((o for o in event.occurrences if o.start_at and not o.time_unknown), None)
    if occurrence is None or not occurrence.start_at or occurrence.time_unknown:
        raise HTTPException(
            status_code=422,
            detail="Время мероприятия не подтверждено — файл календаря не создаётся",
        )
    start, end = occurrence.start_at, occurrence.end_at
    dtstart = start.replace(tzinfo=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    date_lines = [f"DTSTART:{dtstart}"]
    if occurrence.all_day:
        date_lines = [f"DTSTART;VALUE=DATE:{to_public(start):%Y%m%d}"]
        if end:
            date_lines.append(f"DTEND;VALUE=DATE:{to_public(end):%Y%m%d}")
    elif end:
        date_lines.append(f"DTEND:{end.replace(tzinfo=timezone.utc):%Y%m%dT%H%M%SZ}")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Campus Assistant//RU",
        "BEGIN:VEVENT",
        f"UID:{occurrence.id if occurrence_id else event.id}@campus-assistant",
        f"DTSTAMP:{event.updated_at:%Y%m%dT%H%M%SZ}",
        *date_lines,
        f"SUMMARY:{_ics_escape(event.title)}",
        f"LOCATION:{_ics_escape(event.location)}",
        f"DESCRIPTION:{_ics_escape(event.summary)}",
    ]
    if event.registration_url:
        lines.append(f"URL:{event.registration_url}")
    lines += ["END:VEVENT", "END:VCALENDAR", ""]
    return Response(
        content="\r\n".join(lines),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{event.id}.ics"'},
    )


@router.get("/organizations", response_model=list[OrganizationOut])
def organizations(
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> list[OrganizationOut]:
    statement = select(Organization).order_by(Organization.name)
    if category:
        statement = statement.where(Organization.category == category)

    counts = dict(
        db.execute(
            select(Event.organization_id, func.count(Event.id))
            .where(Event.status.in_(VISIBLE_STATUSES))
            .group_by(Event.organization_id)
        ).all()
    )
    organizations_found = [
        org
        for org in db.scalars(statement).all()
        # Заглушки, созданные из строки организатора при импорте, в каталог
        # объединений не попадают: у них нет описания и порядка вступления.
        if (org.description or org.join_info)
        and matches(q, org.name, org.description)
    ]
    return [
        OrganizationOut(
            id=org.id,
            name=org.name,
            category=org.category,
            description=org.description,
            contact_url=org.contact_url,
            telegram_url=org.telegram_url,
            join_info=org.join_info,
            source_url=org.source_url,
            verified_at=iso(org.verified_at),
            events_count=int(counts.get(org.id, 0)),
        )
        for org in organizations_found
    ]


@router.get("/projects", response_model=list[CampusProjectOut])
def projects(
    q: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> list[CampusProjectOut]:
    # Partial scans accumulate current cards, not an indefinite archive of old semesters.
    freshness = utcnow() - timedelta(days=14)
    rows = db.scalars(select(CampusProject).where(CampusProject.active.is_(True),
                                                CampusProject.checked_at >= freshness)
                      .order_by(CampusProject.title, CampusProject.id))
    return [
        CampusProjectOut(id=row.id, title=row.title, source_url=row.source_url, label=row.label,
                         description=row.description, category=row.category,
                         application_url=row.application_url, checked_at=iso(row.checked_at))
        for row in rows if matches(q, row.title, row.description, row.category)
    ]


@router.get("/partners", response_model=list[PartnerOut])
def partners(
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> list[PartnerOut]:
    rows = db.scalars(select(Partner).order_by(Partner.sort_order, Partner.name)).all()
    return [
        PartnerOut(
            id=partner.id,
            name=partner.name,
            role=partner.role,
            url=partner.url,
            status=partner.status,
            is_broken=partner.is_broken,
            verified_at=iso(partner.verified_at),
        )
        for partner in rows
    ]


@router.get("/organizations/{organization_id}", response_model=OrganizationOut)
def organization_detail(
    organization_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> OrganizationOut:
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Объединение не найдено")

    events = list(
        db.scalars(
            select(Event)
            .options(
                selectinload(Event.occurrences),
                selectinload(Event.organization),
                selectinload(Event.source),
                selectinload(Event.certificate),
            )
            .where(Event.organization_id == org.id, Event.status.in_(VISIBLE_STATUSES))
            .order_by(Event.updated_at.desc())
            .limit(50)
        ).all()
    )
    return OrganizationOut(
        id=org.id,
        name=org.name,
        category=org.category,
        description=org.description,
        contact_url=org.contact_url,
        telegram_url=org.telegram_url,
        join_info=org.join_info,
        source_url=org.source_url,
        verified_at=iso(org.verified_at),
        events_count=len(events),
        events=[event_out(event, include_description=False) for event in events],
    )


@router.get("/conflicts", response_model=ConflictOut)
def conflicts(
    eventId: str = Query(alias="eventId"),  # noqa: N803 - имя параметра задано контрактом
    groupId: str | None = Query(default=None, alias="groupId"),  # noqa: N803
    occurrence_id: str | None = Query(default=None, max_length=48),
    db: Session = Depends(get_db),
    _: None = Depends(public_limit(settings.rate_limit_per_minute)),
) -> ConflictOut:
    event = load_event(db, eventId)
    if event.status not in VISIBLE_STATUSES:
        raise HTTPException(status_code=404, detail="Мероприятие не найдено")
    result = compute_conflict(db, groupId, event, select_occurrence(event, occurrence_id))
    payload = conflict_payload(event, groupId, result)
    return ConflictOut(**payload)
