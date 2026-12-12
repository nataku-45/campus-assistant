"""Детерминированная проверка пересечения мероприятия с учебными парами.

ИИ здесь не участвует: интервалы сравниваются полуоткрытыми [start, end).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Event, EventOccurrence, StudentGroup
from ..timeutil import iso, moscow_date, to_public, utcnow
from .schedule import SCHEDULE_MESSAGES, ScheduleState, load_schedule

TRANSFER_MINUTES = 20


@dataclass
class Overlap:
    class_id: str
    subject: str
    room: str | None
    start_at: datetime
    end_at: datetime
    overlap_minutes: int
    kind: str = "overlap"  # overlap | ongoing | tight
    gap_minutes: int | None = None


@dataclass
class ConflictResult:
    state: str  # conflict | no_conflict | cannot_check
    message: str
    overlaps: list[Overlap] = field(default_factory=list)
    schedule_synced_at: datetime | None = None
    schedule_state: ScheduleState | None = None
    coverage_from: date | None = None
    coverage_to: date | None = None
    estimated_end: bool = False
    assumed_duration_minutes: int | None = None


def resolve_occurrence_interval(
    occurrence: EventOccurrence,
    default_minutes: int | None = None,
) -> tuple[datetime | None, datetime | None, bool]:
    """Вернуть интервал события и признак оценки окончания.

    Если окончание не указано, берём настраиваемую длительность по умолчанию.
    Это именно оценка: флаг `estimated` должен попасть в API и интерфейс.
    """
    if occurrence.time_unknown or occurrence.all_day or occurrence.start_at is None:
        return None, None, False
    start = occurrence.start_at
    if occurrence.end_at is not None:
        if occurrence.end_at <= start:
            return None, None, False
        return start, occurrence.end_at, False
    minutes = default_minutes or settings.event_default_duration_minutes
    return start, start + timedelta(minutes=minutes), True


def overlap_minutes(
    a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime
) -> int:
    """Минуты пересечения двух полуоткрытых интервалов; 0, если не пересекаются."""
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    return max(0, int((end - start).total_seconds() / 60))


def compute_conflict(db: Session, group_id: str | None, event: Event,
                     occurrence: EventOccurrence | None = None,
                     assume_duration_minutes: int | None = None) -> ConflictResult:
    if event.status != "published":
        return ConflictResult("cannot_check", "Сеанс отменён или перенесён — проверьте актуальные даты в первоисточнике.")
    if not group_id:
        return ConflictResult("cannot_check", "Учебная группа не выбрана — проверка невозможна")

    group = db.get(StudentGroup, group_id)
    if group is None:
        return ConflictResult("cannot_check", "Группа не найдена — проверка невозможна")

    occurrences = [occurrence] if occurrence is not None else list(event.occurrences)
    if not occurrences:
        return ConflictResult(
            "cannot_check", "У мероприятия не указано время проведения", schedule_synced_at=group.synced_at
        )

    unknown = 0
    invalid = 0
    known: list[tuple[datetime, datetime]] = []
    estimated_end = False
    assumed_duration: int | None = None
    for occurrence in occurrences:
        if (
            occurrence.start_at is not None
            and occurrence.end_at is not None
            and occurrence.end_at <= occurrence.start_at
            and not occurrence.time_unknown
            and not occurrence.all_day
        ):
            invalid += 1
            continue
        start, end, estimated = resolve_occurrence_interval(occurrence, assume_duration_minutes)
        if start is None or end is None:
            unknown += 1
            continue
        known.append((start, end))
        if estimated:
            estimated_end = True
            assumed_duration = assumed_duration or assume_duration_minutes or settings.event_default_duration_minutes

    if not known:
        if invalid:
            return ConflictResult(
                "cannot_check",
                "Некорректное время окончания мероприятия — пересечение проверить нельзя",
                schedule_synced_at=group.synced_at,
            )
        return ConflictResult(
            "cannot_check",
            "Время мероприятия не подтверждено — пересечение проверить нельзя",
            schedule_synced_at=group.synced_at,
        )

    spans = [(moscow_date(start), moscow_date(end - timedelta(microseconds=1))) for start, end in known]
    schedule = load_schedule(db, group, min(first for first, _ in spans), max(last for _, last in spans), utcnow())
    sessions = schedule.classes

    def result(state: str, message: str, overlaps: list[Overlap] | None = None) -> ConflictResult:
        return ConflictResult(
            state,
            message,
            overlaps or [],
            schedule.synced_at,
            schedule.state,
            schedule.first,
            schedule.last,
            estimated_end,
            assumed_duration,
        )

    if schedule.state != "ready":
        return result("cannot_check", SCHEDULE_MESSAGES[schedule.state])

    found: dict[str, Overlap] = {}
    for occurrence_start, occurrence_end in known:
        for lesson in sessions:
            minutes = overlap_minutes(occurrence_start, occurrence_end, lesson.start_at, lesson.end_at)
            if occurrence_start < lesson.end_at and lesson.start_at < occurrence_end and (
                lesson.id not in found or found[lesson.id].overlap_minutes < minutes
            ):
                found[lesson.id] = Overlap(
                    class_id=lesson.id,
                    subject=lesson.subject,
                    room=lesson.room,
                    start_at=lesson.start_at,
                    end_at=lesson.end_at,
                    overlap_minutes=minutes,
                    kind="ongoing" if lesson.start_at <= occurrence_start < lesson.end_at else "overlap",
                )
            elif to_public(lesson.end_at).date() == to_public(occurrence_start).date():
                gap = int((occurrence_start - lesson.end_at).total_seconds() / 60)
                if 0 <= gap < TRANSFER_MINUTES and lesson.id not in found:
                    found[lesson.id] = Overlap(
                        class_id=lesson.id, subject=lesson.subject, room=lesson.room,
                        start_at=lesson.start_at, end_at=lesson.end_at,
                        overlap_minutes=0, kind="tight", gap_minutes=gap,
                    )

    overlaps = sorted(found.values(), key=lambda item: item.start_at)
    if overlaps:
        ongoing = [item for item in overlaps if item.kind == "ongoing"]
        tight = [item for item in overlaps if item.kind == "tight"]
        if ongoing:
            first = ongoing[0]
            message = (f"Не успеваете из-за пары: «{first.subject}» ещё идёт до "
                       f"{to_public(first.end_at):%H:%M}.")
            if len(overlaps) > 1:
                message += f" Ещё пар рядом: {len(overlaps) - 1}."
        elif tight and len(tight) == len(overlaps):
            first = tight[0]
            message = (f"Не успеваете из-за пары: «{first.subject}» заканчивается в "
                       f"{to_public(first.end_at):%H:%M}, до события меньше {TRANSFER_MINUTES} минут.")
            if len(tight) > 1:
                message = f"Не успеваете из-за пары: ближайшая заканчивается в {to_public(first.end_at):%H:%M}, и ещё {len(tight) - 1}."
        else:
            message = "Мероприятие пересекается с учебной парой"
            if len(overlaps) > 1:
                message = f"Мероприятие пересекается с {len(overlaps)} парами"
            if estimated_end:
                message = (f"Возможен конфликт: время окончания не указано, "
                           f"проверка по оценке {assumed_duration} мин. {message}.")
        return result("conflict", message, overlaps)

    if invalid:
        return result("cannot_check", "У части сеансов некорректное время окончания — проверить их нельзя.")

    if unknown:
        return result("cannot_check", "Часть сеансов без точного времени — проверить их нельзя.")

    if not all(schedule.covers(first, last) for first, last in spans):
        return result("cannot_check", SCHEDULE_MESSAGES[schedule.state])

    if estimated_end:
        return result(
            "cannot_check",
            f"Время окончания не указано — проверка по оценке {assumed_duration} мин: "
            "пересечений за это время нет, но полная проверка невозможна.",
        )
    return result("no_conflict", "Сеанс не пересекается с парами по подтверждённому расписанию.")


def conflict_payload(event: Event, group_id: str | None, result: ConflictResult) -> dict:
    return {
        "event_id": event.id,
        "group_id": group_id,
        "state": result.state,
        "overlaps": [
            {
                "class_id": overlap.class_id,
                "subject": overlap.subject,
                "room": overlap.room,
                "start_at": iso(overlap.start_at),
                "end_at": iso(overlap.end_at),
                "overlap_minutes": overlap.overlap_minutes,
                "kind": overlap.kind,
                "gap_minutes": overlap.gap_minutes,
            }
            for overlap in result.overlaps
        ],
        "schedule_synced_at": iso(result.schedule_synced_at),
        "schedule_state": result.schedule_state,
        "coverage_from": result.coverage_from,
        "coverage_to": result.coverage_to,
        "message": result.message,
        "estimated_end": result.estimated_end,
        "assumed_duration_minutes": result.assumed_duration_minutes,
    }
