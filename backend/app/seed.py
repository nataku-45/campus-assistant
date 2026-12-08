"""Демонстрационные данные для локального стенда.

Все записи помечены is_demo=True и показываются в интерфейсе с пометкой
«демонстрационные данные». Это не реальные мероприятия вуза.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import REPO_ROOT, settings
from .integrations import mospolytech, timetable
from .models import (
    CertificatePolicy,
    Event,
    EventDraft,
    EventOccurrence,
    Organization,
    Partner,
    Source,
    StudentGroup,
)
from .security import ensure_seed_user
from .services.imports import store_source
from .timeutil import PUBLIC_TZ, to_utc_naive, utcnow

DEMO_GROUP = "261-338"
SECOND_GROUP = "261-337"


def _week_start(anchor: date | None = None) -> date:
    anchor = anchor or datetime.now(PUBLIC_TZ).date()
    return anchor - timedelta(days=anchor.weekday())


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return to_utc_naive(datetime.combine(day, time(hour, minute), tzinfo=PUBLIC_TZ))


def _event(
    db: Session,
    *,
    organization: Organization,
    source: Source,
    title: str,
    summary: str,
    location: str,
    start: datetime | None,
    end: datetime | None,
    time_unknown: bool = False,
    status: str = "published",
    certificate: str = "unknown",
    certificate_note: str | None = None,
    registration_url: str | None = None,
    event_format: str | None = None,
    verified_by: str | None = None,
) -> Event:
    event = Event(
        organization_id=organization.id,
        source_id=source.id,
        title=title,
        summary=summary,
        location=location,
        status=status,
        format=event_format,
        registration_url=registration_url,
        is_demo=True,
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
    db.add(
        CertificatePolicy(
            event_id=event.id,
            status=certificate,
            eligibility="Только для студентов МосПолитеха" if certificate == "confirmed_yes" else None,
            issuer="Организаторы мероприятия" if certificate == "confirmed_yes" else None,
            evidence_source_id=source.id if certificate != "unknown" else None,
            verified_by=verified_by if certificate != "unknown" else None,
            verified_at=utcnow() if certificate != "unknown" else None,
            note=certificate_note,
        )
    )
    db.commit()
    db.refresh(event)
    return event


def load_organizations(db: Session) -> dict[str, Organization]:
    """Загружает официальный каталог 20 объединений (проверен 27.10.2026).

    Это настоящие данные: названия, описания, ссылки и порядок вступления взяты
    из каталога сообщества «Афиша внеучебки Московского Политеха».
    """
    payload = json.loads(
        (REPO_ROOT / "fixtures" / "organizations_2026.json").read_text(encoding="utf-8")
    )
    verified_on = date.fromisoformat(payload["verified_at"])
    verified_at = to_utc_naive(datetime.combine(verified_on, time.min, tzinfo=PUBLIC_TZ))
    result: dict[str, Organization] = {}

    for item in payload["organizations"]:
        organization = db.scalar(select(Organization).where(Organization.name == item["name"]))
        if organization is None:
            organization = Organization(name=item["name"])
            db.add(organization)
        organization.category = item["category"]
        organization.description = item["description"]
        organization.join_info = item["join_info"]
        organization.contact_url = item.get("vk")
        organization.telegram_url = item.get("telegram")
        organization.source_url = payload["source_url"]
        organization.verified_at = verified_at
        db.flush()
        result[item["name"]] = organization

    db.commit()
    return result


def load_partners(db: Session) -> list[Partner]:
    """Внешние проекты и партнёры (раздел 7 каталога, проверено 27.10.2026).

    Не входят в каталог объединений вуза, поэтому показываются отдельным списком.
    """
    payload = json.loads(
        (REPO_ROOT / "fixtures" / "organizations_2026.json").read_text(encoding="utf-8")
    )
    verified_on = date.fromisoformat(payload["verified_at"])
    verified_at = to_utc_naive(datetime.combine(verified_on, time.min, tzinfo=PUBLIC_TZ))
    result: list[Partner] = []

    for index, item in enumerate(payload.get("partners", [])):
        partner = db.scalar(select(Partner).where(Partner.name == item["name"]))
        if partner is None:
            partner = Partner(name=item["name"])
            db.add(partner)
        partner.role = item.get("role")
        partner.url = item.get("url")
        partner.status = item.get("status", "работает")
        partner.is_broken = "не работает" in partner.status.lower()
        partner.source_url = payload["source_url"]
        partner.verified_at = verified_at
        partner.sort_order = index
        db.flush()
        result.append(partner)

    db.commit()
    return result


def load_vk_communities(db: Session) -> list[Organization]:
    """Профбюро факультетов из VK (описания получены через API 18.11.2026).

    Дополняют официальный каталог: в DOCX их не было, но их посты и мероприятия
    регулярно появляются в лентах, поэтому сообщества нужны в справочнике.
    """
    path = REPO_ROOT / "fixtures" / "vk" / "faculty_communities.json"
    if not path.is_file():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    verified_on = date.fromisoformat(payload["verified_at"])
    verified_at = to_utc_naive(datetime.combine(verified_on, time.min, tzinfo=PUBLIC_TZ))
    result: list[Organization] = []

    for item in payload.get("organizations", []):
        organization = db.scalar(select(Organization).where(Organization.name == item["name"]))
        if organization is None:
            organization = Organization(name=item["name"])
            db.add(organization)
        organization.category = item.get("category", "общественная")
        organization.description = item.get("description")
        organization.join_info = item.get("join_info")
        organization.contact_url = item.get("vk")
        organization.telegram_url = item.get("telegram")
        organization.source_url = item.get("vk")
        organization.verified_at = verified_at
        db.flush()
        result.append(organization)

    db.commit()
    return result


def seed_initial_data(db: Session, *, force: bool = False) -> None:
    """Идемпотентная инициализация: справочники вуза всегда, демо-события — по флагу.

    Реальные данные (группы, расписание, каталог объединений) нужны любому стенду.
    Демонстрационные события создаются только при DEMO_DATA_ENABLED=true.
    """
    ensure_seed_user(db)

    if not settings.bootstrap_reference_data:
        return

    # Справочник групп: реальный список вуза, при недоступности — две тестовые группы.
    try:
        mospolytech.load_groups(db)
    except mospolytech.MospolytechError:
        for code in (DEMO_GROUP, SECOND_GROUP):
            mospolytech.ensure_group(db, code)
        db.commit()

    # Расписание: настоящие пары из сервиса вуза, при сбое — согласованный CSV.
    week = _week_start()
    for group_code, file_name in ((DEMO_GROUP, "schedule_261-338.csv"), (SECOND_GROUP, "schedule_261-337.csv")):
        group = db.scalar(select(StudentGroup).where(StudentGroup.code == group_code))
        if group is not None and group.synced_at is not None:
            continue
        try:
            mospolytech.sync_group(db, group_code, week - timedelta(days=7), week + timedelta(days=21))
        except mospolytech.MospolytechError:
            try:
                timetable.sync_group(db, group_code, file_name)
            except timetable.TimetableError:
                continue

    organizations = load_organizations(db)
    load_vk_communities(db)
    load_partners(db)

    if not settings.demo_data_enabled:
        return
    if db.scalar(select(Event).where(Event.is_demo.is_(True)).limit(1)) and not force:
        return

    editor = ensure_seed_user(db)

    chess_source, _ = store_source(
        db,
        kind="fixture",
        raw_text=(
            "Турнир по шахматам\n"
            "16 ноября, 10:00–11:30. Корпус ЛК, 3 этаж, ауд. 314.\n"
            "Приглашаются все студенты. Регистрация по ссылке организатора.\n"
            "Демонстрационная публикация для локального стенда."
        ),
        url="https://example.org/demo/chess-tournament",
        is_demo=True,
    )
    _event(
        db,
        organization=organizations["Студенческий спортивный клуб"],
        source=chess_source,
        title="Турнир по шахматам",
        summary="Открытый турнир для студентов, подходит новичкам. Регистрация по ссылке организатора.",
        location="Корпус ЛК, 3 этаж, ауд. 314",
        start=_at(week, 10, 0),
        end=_at(week, 11, 30),
        certificate="confirmed_no",
        certificate_note="Организатор подтвердил, что справка о посещении не выдаётся.",
        verified_by=editor.id,
        event_format="Очно",
    )

    portfolio_source, _ = store_source(
        db,
        kind="fixture",
        raw_text=(
            "Мастер-класс по портфолио\n"
            "17 ноября, 12:20–13:50, ауд. А-302. Центр карьеры.\n"
            "Разберём структуру портфолио и типичные ошибки.\n"
            "Демонстрационная публикация для локального стенда."
        ),
        url="https://example.org/demo/portfolio",
        is_demo=True,
    )
    _event(
        db,
        organization=organizations["Стартап-клуб Московского Политеха"],
        source=portfolio_source,
        title="Мастер-класс по портфолио",
        summary="Разбор структуры портфолио и типичных ошибок при подаче заявок.",
        location="А-302",
        start=_at(week + timedelta(days=1), 12, 20),
        end=_at(week + timedelta(days=1), 13, 50),
        certificate="unknown",
        event_format="Очно",
    )

    robots_source, _ = store_source(
        db,
        kind="fixture",
        raw_text=(
            "Конференция «Робототехника 2025»\n"
            "18 ноября, 12:20–13:50, ауд. А-404.\n"
            "Справка о посещении выдаётся участникам, подтверждено организаторами.\n"
            "Демонстрационная публикация для локального стенда."
        ),
        url="https://example.org/demo/robotics",
        is_demo=True,
    )
    _event(
        db,
        organization=organizations["Студенческое научное общество Московского Политеха"],
        source=robots_source,
        title="Робототехника 2025",
        summary="Студенческая конференция по робототехнике: проекты, стенды, обсуждение.",
        location="А-404",
        start=_at(week + timedelta(days=2), 12, 20),
        end=_at(week + timedelta(days=2), 13, 50),
        certificate="confirmed_yes",
        certificate_note="Справка о посещении подтверждена организаторами.",
        verified_by=editor.id,
        event_format="Очно",
    )

    ai_source, _ = store_source(
        db,
        kind="fixture",
        raw_text=(
            "Дискуссия о будущем ИИ\n"
            "19 ноября, 10:40–12:20, ауд. Б-512.\n"
            "Свободное обсуждение, справка не упоминается.\n"
            "Демонстрационная публикация для локального стенда."
        ),
        url="https://example.org/demo/ai-talk",
        is_demo=True,
    )
    _event(
        db,
        organization=organizations["Студенческое научное общество Московского Политеха"],
        source=ai_source,
        title="Дискуссия о будущем ИИ",
        summary="Открытая дискуссия о применении ИИ в образовании и повседневной жизни.",
        location="Б-512",
        start=_at(week + timedelta(days=3), 10, 40),
        end=_at(week + timedelta(days=3), 12, 20),
        certificate="unknown",
        event_format="Очно",
    )

    debates_source, _ = store_source(
        db,
        kind="fixture",
        raw_text=(
            "Набор волонтёров на городской форум\n"
            "Волонтёрский центр приглашает в команду форума. Время инструктажа уточняется.\n"
            "Корпус ЛК, ауд. 312. Демонстрационная публикация для локального стенда."
        ),
        url="https://example.org/demo/volunteer",
        is_demo=True,
    )
    _event(
        db,
        organization=organizations["Волонтерский центр Московского Политеха"],
        source=debates_source,
        title="Набор волонтёров на городской форум",
        summary="Волонтёрский центр набирает команду на форум; время инструктажа уточняется.",
        location="Корпус ЛК, ауд. 312",
        start=None,
        end=None,
        time_unknown=True,
        certificate="unknown",
    )

    postponed_source, _ = store_source(
        db,
        kind="fixture",
        raw_text=(
            "Встреча с работодателем перенесена\n"
            "Новая дата уточняется. Следите за обновлениями.\n"
            "Демонстрационная публикация для локального стенда."
        ),
        url="https://example.org/demo/employer",
        is_demo=True,
    )
    _event(
        db,
        organization=organizations["Стартап-клуб Московского Политеха"],
        source=postponed_source,
        title="Встреча с работодателем",
        summary="Встреча перенесена, новая дата уточняется у организатора.",
        location="Корпус ЛК, ауд. 210",
        start=None,
        end=None,
        time_unknown=True,
        status="postponed",
        certificate="unknown",
    )

    # Черновик в очереди редактора: демонстрирует ручную проверку, а не публикацию.
    queue_source, _ = store_source(
        db,
        kind="fixture",
        raw_text=(
            "Хакатон по веб-разработке\n"
            "Срок заявки — 25 ноября. Сам хакатон пройдёт в первую субботу декабря.\n"
            "Место уточняется. Демонстрационная публикация для стенда."
        ),
        url="https://example.org/demo/hackathon",
        is_demo=True,
    )
    db.add(
        EventDraft(
            source_id=queue_source.id,
            status="needs_review",
            extraction_json={
                "title": {"value": "Хакатон по веб-разработке", "evidence": "Хакатон по веб-разработке"},
                "start_at": {"value": None, "evidence": None},
                "end_at": {"value": None, "evidence": None},
                "registration_deadline": {"value": None, "evidence": "Срок заявки — 25 ноября"},
                "location": {"value": None, "evidence": None},
                "organizer": {"value": None, "evidence": None},
                "eligibility": {"value": None, "evidence": None},
                "format": {"value": None, "evidence": None},
                "registration_url": {"value": None, "evidence": None},
                "certificate_mentioned_in_source": {"value": None, "evidence": None},
                "summary": {
                    "value": "Хакатон по веб-разработке, заявки до 25 ноября.",
                    "evidence": "Срок заявки — 25 ноября",
                },
            },
            confidence_flags=["missing:start_at", "missing:location", "relative_date"],
            review_note="Дата самого хакатона относительная — нужно уточнить у организатора.",
        )
    )
    db.commit()
