"""Закрытая редакторская панель: импорт, проверка черновиков, справки, расписание."""
from __future__ import annotations

import io
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..db import get_db
from ..integrations import llm, mospolytech, sources, timetable
from ..models import (
    AuditLog,
    EditorUser,
    Event,
    EventDraft,
    EventOccurrence,
    ImportJob,
)
from ..ratelimit import check_limit
from ..schemas import (
    AuditOut,
    CertificateIn,
    DraftOut,
    DraftPatchIn,
    DraftRejectIn,
    EditorOut,
    EventOut,
    EventPatchIn,
    ImportJobOut,
    ImportTextIn,
    ImportUrlIn,
    LoginIn,
    ScheduleSyncIn,
    SourceRef,
    TokenOut,
    audit_out,
    draft_out,
    event_out,
    import_job_out,
)
from ..security import (
    create_session,
    drop_session,
    get_current_user,
    require_admin,
    verify_password,
)
from ..services import audit, certificates, imports
from ..services.imports import (
    SUPPORTED_FIELDS,
    build_event_from_draft,
    create_draft,
    field_value,
    store_source,
    validate_for_publish,
)
from ..timeutil import PUBLIC_TZ, iso, parse_iso_datetime, utcnow

router = APIRouter(prefix="/api/admin", tags=["admin"])

IMAGE_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


def _load_draft(db: Session, draft_id: str) -> EventDraft:
    draft = db.scalar(
        select(EventDraft)
        .options(selectinload(EventDraft.source))
        .where(EventDraft.id == draft_id)
    )
    if draft is None:
        raise HTTPException(status_code=404, detail="Черновик не найден")
    return draft


def _load_admin_event(db: Session, event_id: str) -> Event:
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


# --------------------------------------------------------------------------- #
# Вход
# --------------------------------------------------------------------------- #
@router.post("/login", response_model=TokenOut)
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenOut:
    check_limit(request, limit=settings.admin_rate_limit_per_minute, scope="login")
    user = db.scalar(select(EditorUser).where(EditorUser.login == payload.login))
    if user is None or not user.active or not verify_password(payload.password, user.password_hash):
        # Одинаковый ответ не даёт понять, существует ли логин.
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    token = create_session(db, user)
    audit.record(db, actor_id=user.id, action="auth.login", entity="editor_user", entity_id=user.id)
    db.commit()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    return TokenOut(user=EditorOut(id=user.id, login=user.login, role=user.role), expires_in_hours=settings.session_ttl_hours)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> Response:
    drop_session(db, request.cookies.get(settings.session_cookie_name))
    audit.record(db, actor_id=user.id, action="auth.logout", entity="editor_user", entity_id=user.id)
    db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=EditorOut)
def me(user: EditorUser = Depends(get_current_user)) -> EditorOut:
    return EditorOut(id=user.id, login=user.login, role=user.role)


# --------------------------------------------------------------------------- #
# Черновики
# --------------------------------------------------------------------------- #
@router.get("/drafts", response_model=list[DraftOut])
def drafts(
    draft_status: str | None = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    _: EditorUser = Depends(get_current_user),
) -> list[DraftOut]:
    statement = select(EventDraft).options(selectinload(EventDraft.source)).order_by(EventDraft.updated_at.desc())
    if draft_status:
        statement = statement.where(EventDraft.status == draft_status)
    statement = statement.limit(max(1, min(limit, 200)))
    return [draft_out(draft, include_source_text=False) for draft in db.scalars(statement).all()]


@router.get("/drafts/{draft_id}", response_model=DraftOut)
def draft_detail(
    draft_id: str,
    db: Session = Depends(get_db),
    _: EditorUser = Depends(get_current_user),
) -> DraftOut:
    return draft_out(_load_draft(db, draft_id))


@router.patch("/drafts/{draft_id}", response_model=DraftOut)
def patch_draft(
    draft_id: str,
    payload: DraftPatchIn,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> DraftOut:
    draft = _load_draft(db, draft_id)
    if draft.status in {"approved", "rejected"}:
        raise HTTPException(status_code=409, detail="Черновик уже обработан и не редактируется")

    unknown = set(payload.fields) - set(SUPPORTED_FIELDS)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Неизвестные поля: {', '.join(sorted(unknown))}")

    extraction = dict(draft.extraction_json or {})
    for name, value in payload.fields.items():
        text = value.strip() if isinstance(value, str) else None
        if name in {"start_at", "end_at", "registration_deadline"} and text:
            if parse_iso_datetime(text) is None:
                raise HTTPException(status_code=422, detail=f"Поле {name}: ожидается ISO-дата и время")
        extraction[name] = {
            "value": text or None,
            "evidence": "правка редактора" if text else None,
        }

    before = {"extraction": draft.extraction_json}
    draft.extraction_json = extraction
    draft.status = "needs_review"
    draft.manually_edited = True
    draft.reviewer_id = user.id
    if payload.note:
        draft.review_note = payload.note
    audit.record(
        db,
        actor_id=user.id,
        action="draft.edit",
        entity="event_draft",
        entity_id=draft.id,
        before=before,
        after={"extraction": extraction},
    )
    db.commit()
    db.refresh(draft)
    return draft_out(draft)


@router.post("/drafts/{draft_id}/approve", response_model=EventOut)
def approve_draft(
    draft_id: str,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> EventOut:
    draft = _load_draft(db, draft_id)
    if draft.status == "approved":
        raise HTTPException(status_code=409, detail="Черновик уже опубликован")

    errors = validate_for_publish(draft.extraction_json or {})
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})

    title = field_value(draft.extraction_json, "title")
    existing = db.scalar(
        select(Event).where(Event.source_id == draft.source_id, Event.title == title)
    )
    before_dates = sorted(
        (iso(o.start_at), iso(o.end_at)) for o in existing.occurrences
    ) if existing else []

    event = build_event_from_draft(db, draft)

    after_dates = sorted((iso(o.start_at), iso(o.end_at)) for o in event.occurrences)
    if before_dates and before_dates != after_dates:
        certificates.mark_for_recheck(db, event, user.id, "перенос даты или времени")

    draft.status = "approved"
    draft.reviewer_id = user.id
    audit.record(
        db,
        actor_id=user.id,
        action="draft.approve",
        entity="event",
        entity_id=event.id,
        before={"draft_id": draft.id, "dates": before_dates},
        after={"draft_id": draft.id, "dates": after_dates},
    )
    db.commit()
    db.refresh(event)
    return event_out(event)


@router.post("/drafts/{draft_id}/reject", response_model=DraftOut)
def reject_draft(
    draft_id: str,
    payload: DraftRejectIn,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> DraftOut:
    draft = _load_draft(db, draft_id)
    if draft.status == "approved":
        raise HTTPException(status_code=409, detail="Опубликованный черновик нельзя отклонить")
    draft.status = "rejected"
    draft.review_note = payload.note
    draft.reviewer_id = user.id
    audit.record(
        db,
        actor_id=user.id,
        action="draft.reject",
        entity="event_draft",
        entity_id=draft.id,
        after={"note": payload.note},
    )
    db.commit()
    db.refresh(draft)
    return draft_out(draft)


# --------------------------------------------------------------------------- #
# Импорт источников
# --------------------------------------------------------------------------- #
def _extract_and_draft(
    db: Session,
    *,
    source,
    text: str | None,
    image_bytes: bytes | None,
    content_type: str,
    job: ImportJob,
    deduplicated: bool,
) -> DraftOut:
    if deduplicated:
        existing = db.scalar(
            select(EventDraft)
            .options(selectinload(EventDraft.source))
            .where(EventDraft.source_id == source.id)
            .order_by(EventDraft.created_at.desc())
        )
        if existing is not None:
            job.status = "duplicate"
            job.finished_at = utcnow()
            db.commit()
            out = draft_out(existing)
            out.deduplicated = True
            return out

    result = llm.extract(
        text,
        image_bytes=image_bytes,
        content_type=content_type,
        source_hint=iso(source.published_at),
    )
    flags = list(result.flags)
    if not result.ok:
        flags.append("ai_unavailable")
    status_value = "new" if result.ok and not result.flags else "needs_review"
    draft = create_draft(
        db,
        source=source,
        extraction=result.extraction,
        flags=flags,
        status=status_value,
        note=result.error if not result.ok else None,
    )

    job.source_id = source.id
    job.status = "completed" if result.ok else "degraded"
    job.error = result.error
    job.finished_at = utcnow()
    db.commit()
    out = draft_out(draft)
    out.deduplicated = deduplicated
    return out


@router.post("/imports/text", response_model=DraftOut)
def import_text(
    payload: ImportTextIn,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> DraftOut:
    job = ImportJob(kind="text", status="running")
    db.add(job)
    db.commit()

    published_at = parse_iso_datetime(payload.published_at)
    source, created = store_source(
        db,
        kind="post",
        raw_text=payload.text,
        url=payload.url,
        published_at=published_at,
        channel_id=payload.channel_id,
        message_id=payload.message_id,
        is_demo=payload.is_demo,
    )
    return _extract_and_draft(
        db,
        source=source,
        text=payload.text,
        image_bytes=None,
        content_type="text/plain",
        job=job,
        deduplicated=not created,
    )


@router.post("/imports/poster", response_model=DraftOut)
def import_poster(
    file: UploadFile = File(...),
    caption: str | None = Form(default=None),
    is_demo: bool = Form(default=False),
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> DraftOut:
    raw = file.file.read(settings.llm_max_image_bytes + 1)
    if len(raw) > settings.llm_max_image_bytes:
        raise HTTPException(status_code=413, detail="Файл больше допустимого размера")
    content_type = (file.content_type or "").lower()
    if content_type not in IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Разрешены только PNG, JPEG и WebP")
    try:
        Image.open(io.BytesIO(raw)).verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=415, detail="Файл не является корректным изображением") from exc

    job = ImportJob(kind="poster", status="running")
    db.add(job)
    db.commit()

    source, created = store_source(
        db,
        kind="poster",
        raw_text=caption,
        image_bytes=raw,
        image_ext=IMAGE_TYPES[content_type],
        is_demo=is_demo,
    )
    return _extract_and_draft(
        db,
        source=source,
        text=caption,
        image_bytes=raw,
        content_type=content_type,
        job=job,
        deduplicated=not created,
    )


@router.post("/imports/by-url", response_model=DraftOut)
def import_by_url(
    payload: ImportUrlIn,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> DraftOut:
    job = ImportJob(kind="url", status="running")
    db.add(job)
    db.commit()
    try:
        canonical, text = sources.fetch_text(payload.url)
    except sources.SourceFetchError as exc:
        job.status = "failed"
        job.error = str(exc)
        job.finished_at = utcnow()
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    source, created = store_source(db, kind="link", raw_text=text, url=canonical)
    return _extract_and_draft(
        db,
        source=source,
        text=text,
        image_bytes=None,
        content_type="text/html",
        job=job,
        deduplicated=not created,
    )


@router.get("/sources/{source_id}/image")
def source_image(
    source_id: str,
    db: Session = Depends(get_db),
    _: EditorUser = Depends(get_current_user),
) -> FileResponse:
    from ..models import Source

    source = db.get(Source, source_id)
    if source is None or not source.image_path:
        raise HTTPException(status_code=404, detail="У источника нет изображения")
    path = imports.resolve_media_path(source.image_path)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="Файл изображения не найден")
    return FileResponse(path)


# --------------------------------------------------------------------------- #
# Мероприятия и справки
# --------------------------------------------------------------------------- #
@router.get("/events", response_model=list[EventOut])
def admin_events(
    q: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    _: EditorUser = Depends(get_current_user),
) -> list[EventOut]:
    statement = (
        select(Event)
        .options(
            selectinload(Event.occurrences),
            selectinload(Event.organization),
            selectinload(Event.source),
            selectinload(Event.certificate),
        )
        .order_by(Event.updated_at.desc())
    )
    # WHERE обязан применяться до LIMIT: иначе поиск смотрит только первые N строк.
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                Event.title.ilike(pattern),
                Event.summary.ilike(pattern),
                Event.location.ilike(pattern),
            )
        )
    statement = statement.limit(max(1, min(limit, 300)))
    return [event_out(event) for event in db.scalars(statement).all()]


@router.get("/events/{event_id}", response_model=EventOut)
def admin_event(
    event_id: str,
    db: Session = Depends(get_db),
    _: EditorUser = Depends(get_current_user),
) -> EventOut:
    return event_out(_load_admin_event(db, event_id))


@router.patch("/events/{event_id}", response_model=EventOut)
def patch_event(
    event_id: str,
    payload: EventPatchIn,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> EventOut:
    event = _load_admin_event(db, event_id)
    before = {
        "title": event.title,
        "status": event.status,
        "location": event.location,
        "dates": [(iso(o.start_at), iso(o.end_at)) for o in event.occurrences],
    }

    data = payload.model_dump(exclude_unset=True)
    for field in ("title", "summary", "description", "format", "location", "registration_url", "status"):
        if field in data:
            setattr(event, field, data[field])

    dates_changed = any(key in data for key in ("start_at", "end_at", "time_unknown"))
    if dates_changed:
        current = event.occurrences[0] if event.occurrences else None
        start_at = (
            parse_iso_datetime(data["start_at"]) if data.get("start_at") else current.start_at if current else None
        )
        end_at = (
            parse_iso_datetime(data["end_at"]) if data.get("end_at") else current.end_at if current else None
        )
        time_unknown = bool(data.get("time_unknown", current.time_unknown if current else False))
        if data.get("start_at") and start_at is None:
            raise HTTPException(status_code=422, detail="start_at: ожидается ISO-дата и время")
        for occurrence in list(event.occurrences):
            db.delete(occurrence)
        db.flush()
        db.add(
            EventOccurrence(
                event_id=event.id,
                start_at=start_at,
                end_at=end_at,
                time_unknown=time_unknown or start_at is None,
                version=event.version + 1,
            )
        )
        certificates.mark_for_recheck(db, event, user.id, "изменение даты или времени")

    event.version += 1
    event.updated_at = utcnow()
    audit.record(
        db,
        actor_id=user.id,
        action="event.update",
        entity="event",
        entity_id=event.id,
        before=before,
        after={
            "title": event.title,
            "status": event.status,
            "location": event.location,
            "dates": data.get("start_at"),
        },
    )
    db.commit()
    db.refresh(event)
    return event_out(event)


@router.put("/events/{event_id}/certificate", response_model=EventOut)
def update_certificate(
    event_id: str,
    payload: CertificateIn,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(get_current_user),
) -> EventOut:
    event = _load_admin_event(db, event_id)
    try:
        certificates.set_certificate(db, event, user, payload)
    except certificates.CertificateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.refresh(event)
    return event_out(event)


# --------------------------------------------------------------------------- #
# Расписание, задания, аудит
# --------------------------------------------------------------------------- #
@router.post("/schedules/sync")
def sync_schedule(
    payload: ScheduleSyncIn,
    db: Session = Depends(get_db),
    user: EditorUser = Depends(require_admin),
) -> dict:
    job = ImportJob(kind="schedule", status="running")
    db.add(job)
    db.commit()

    if payload.provider == "dmami":
        if not payload.group_code:
            raise HTTPException(status_code=422, detail="Для provider=dmami нужен group_code")
        today = datetime.now(PUBLIC_TZ).date()
        try:
            result = mospolytech.sync_group(db, payload.group_code, today - timedelta(days=60), today + timedelta(days=90))
        except mospolytech.MospolytechError as exc:
            job.status = "failed"
            job.error = str(exc)
            job.finished_at = utcnow()
            db.commit()
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        results = [result]
        source_name = "rasp.dmami.ru"
    else:
        source_file = payload.source_file or "schedule_261-338.csv"
        try:
            path = timetable.resolve_fixture(source_file)
            codes = [payload.group_code] if payload.group_code else timetable.list_groups_in_file(path)
            if not codes:
                raise timetable.TimetableError("В файле не найдено ни одной группы")
            results = [timetable.sync_group(db, code, source_file) for code in codes]
        except (timetable.TimetableError, OSError, ValueError) as exc:
            job.status = "failed"
            job.error = str(exc)
            job.finished_at = utcnow()
            db.commit()
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        source_name = source_file

    job.status = "completed"
    job.finished_at = utcnow()
    audit.record(
        db,
        actor_id=user.id,
        action="schedule.sync",
        entity="student_group",
        entity_id=",".join(result["group"].code for result in results),
        after={"source": source_name, "created": sum(r["created"] for r in results)},
    )
    db.commit()
    return {
        "synced": [
            {"group": r["group"].code, "created": r["created"], "replaced": r["replaced"]} for r in results
        ],
        "source": source_name,
        "synced_at": iso(results[0]["group"].synced_at),
    }


@router.get("/imports/jobs", response_model=list[ImportJobOut])
def import_jobs(
    limit: int = 50,
    db: Session = Depends(get_db),
    _: EditorUser = Depends(get_current_user),
) -> list[ImportJobOut]:
    statement = select(ImportJob).order_by(ImportJob.started_at.desc()).limit(max(1, min(limit, 200)))
    return [import_job_out(job) for job in db.scalars(statement).all()]


@router.get("/audit-log", response_model=list[AuditOut])
def audit_log(
    limit: int = 100,
    db: Session = Depends(get_db),
    _: EditorUser = Depends(get_current_user),
) -> list[AuditOut]:
    entries = db.scalars(
        select(AuditLog).order_by(AuditLog.at.desc()).limit(max(1, min(limit, 500)))
    ).all()
    logins = {
        user.id: user.login for user in db.scalars(select(EditorUser)).all()
    }
    return [audit_out(entry, logins.get(entry.actor_id or "")) for entry in entries]
