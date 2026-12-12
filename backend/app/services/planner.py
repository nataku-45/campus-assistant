"""Read-only подбор: сначала проверенный интервал, потом предпочтения."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal

import snowballstemmer
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from ..config import settings
from ..integrations import planner_llm
from ..models import CITY_FEED_KIND, Event, EventOccurrence, Source, StudentGroup
from ..timeutil import day_bounds_msk, moscow_date, utcnow
from .conflict import TRANSFER_MINUTES, resolve_occurrence_interval
from .schedule import Schedule, load_schedule

Timing = Literal["window", "after_classes", "free_day", "before_classes"]
TimingPreference = Literal["any", "window", "after_classes", "free_day"]
Scope = Literal["all", "campus", "city"]
AIState = Literal["not_requested", "used", "fallback"]

_TOKEN = re.compile(r"[^\W_]+")
_TOPIC_SEPARATOR = re.compile(r"[,;/\n]+|\b(?:или|и)\b", re.IGNORECASE)
_RUSSIAN_WORD = re.compile(r"[а-я]+")
_STOP_WORDS = frozenset(
    "хочу мне для про либо что как это над при ищу найти после между рядом можно "
    "тема тематике мероприятие мероприятия события событие в на к с по у о об из от".split()
)


@dataclass
class Candidate:
    occurrence: EventOccurrence
    timing: Timing
    reason: str
    score: int
    interest_score: int
    estimated_end: bool = False


@dataclass
class Plan:
    schedule: Schedule
    ai_state: AIState = "not_requested"
    recommendations: list[Candidate] = field(default_factory=list)
    conflicts: int = 0
    unverified: int = 0
    estimated: int = 0
    has_query: bool = False
    has_candidates: bool = False
    partial_ai_scope: bool = False

    @property
    def estimate_note(self) -> str:
        if not self.estimated:
            return ""
        return (
            f" У части событий ({self.estimated}) время окончания не указано — "
            f"проверка по оценке {settings.event_default_duration_minutes} мин."
        )

    @property
    def message(self) -> str:
        if self.schedule.state == "unavailable":
            return "Расписание группы недоступно — проверить мероприятия нельзя."
        if self.schedule.state == "stale":
            return "Расписание группы устарело — проверить мероприятия нельзя."
        if self.schedule.state == "outside_coverage":
            return "Не подтверждено расписание на весь выбранный период. Укажите другие даты."
        if self.has_query and self.has_candidates:
            scope_note = " Часть афиши проверена только по словам." if self.partial_ai_scope else ""
            if not self.recommendations:
                return "По этой теме нет подтверждённых совпадений среди событий без накладок. Попробуйте другую тему или неделю." + scope_note + self.estimate_note
            return "Найдены события по вашей теме без пересечения с парами. Время на дорогу не учитывается." + scope_note + self.estimate_note
        if not self.recommendations:
            if self.unverified:
                return "Есть события без точного времени — их нельзя проверить по расписанию."
            return "На выбранные даты нет предстоящих мероприятий, для которых подтверждено отсутствие пересечений."
        return "Рекомендации проверены по расписанию группы. Время на дорогу не учитывается." + self.estimate_note


def _load_occurrences(db: Session, start: datetime, end: datetime, now: datetime, scope: Scope) -> list[EventOccurrence]:
    # Каталог может показывать прошлые/перенесённые события; planner — только
    # ещё не начавшиеся опубликованные сеансы с известной датой.
    event = joinedload(EventOccurrence.event)
    relevant = (
        select(EventOccurrence)
        .join(Event)
        .where(
            Event.status == "published",
            EventOccurrence.start_at >= start,
            EventOccurrence.start_at < end,
            # Полночь у события с неизвестным временем — дата, не фактическое начало.
            or_(
                EventOccurrence.start_at >= now,
                and_(
                    EventOccurrence.start_at >= day_bounds_msk(moscow_date(now))[0],
                    or_(EventOccurrence.time_unknown.is_(True), EventOccurrence.all_day.is_(True)),
                ),
            ),
        )
        .options(
            event.joinedload(Event.organization),
            event.joinedload(Event.source).load_only(Source.id, Source.kind, Source.url, Source.retrieved_at, Source.published_at),
            event.joinedload(Event.certificate),
        )
    )
    if not settings.demo_data_enabled:
        relevant = relevant.where(Event.is_demo.is_(False))
    if scope != "all":
        is_city = Event.source.has(Source.kind == CITY_FEED_KIND)
        relevant = relevant.where(is_city if scope == "city" else ~is_city)
    return list(db.scalars(relevant))


def _classify(start: datetime, end: datetime, intervals: list[tuple[datetime, datetime]]) -> tuple[Timing, int, str]:
    first_day, _ = day_bounds_msk(moscow_date(start))
    _, last_day = day_bounds_msk(moscow_date(end - timedelta(microseconds=1)))
    before = [stop for begin, stop in intervals if begin < last_day and first_day < stop <= start]
    after = [begin for begin, stop in intervals if stop > first_day and end <= begin < last_day]
    if before:
        wait = (start - max(before)) // timedelta(minutes=1)
        warning = ""
        if wait < TRANSFER_MINUTES:
            warning = f" На переход после пары — {wait} мин. Можно не успеть."
        if after:
            spare = (min(after) - end) // timedelta(minutes=1)
            return "window", 36 + min(wait, spare, 15) // 3, "Мероприятие помещается в окно между парами." + warning
        return "after_classes", 36 - min(wait, 240) // 10, "Начинается после последней пары." + warning
    if after:
        return "before_classes", 10, "Заканчивается до первой пары."
    return "free_day", 20, "В расписании нет пар на даты проведения."


def _stems(value: str, *, query: bool = False) -> set[str]:
    words = set(_TOKEN.findall(value.casefold().replace("ё", "е")))
    if query:
        words -= _STOP_WORDS
    russian = {word for word in words if _RUSSIAN_WORD.fullmatch(word)}
    return (words - russian) | set(snowballstemmer.stemmer("russian").stemWords(russian))


def _interest_score(event: Event, topics: list[set[str]]) -> int:
    if not topics:
        return 0
    title = _stems(event.title)
    all_words = title | _stems(event.description or event.summary or "")
    # Слова внутри одной темы должны встретиться все; «кино или выставки» — две темы.
    return max((len(topic) + len(topic & title) for topic in topics if topic <= all_words), default=0)


def _rank_key(item: Candidate) -> tuple:
    return (-item.score, item.occurrence.start_at, item.occurrence.event.title.casefold(), item.occurrence.event_id, item.occurrence.id)


def _match_ai(query: str, candidates: list[Candidate], limit: int) -> tuple[list[Candidate] | None, bool]:
    # При большом диапазоне сначала проверяем текстовые совпадения, затем другие
    # кандидаты. За пределами лимита текстовые совпадения остаются доступны.
    ordered = sorted(candidates, key=lambda item: (item.interest_score <= 0, _rank_key(item)))
    head = ordered[:planner_llm.MAX_CANDIDATES]
    prompt_candidates = [
        {
            "number": index,
            "title": item.occurrence.event.title[:200],
            "description": " ".join((item.occurrence.event.summary or item.occurrence.event.description or "").split())[:240],
        }
        for index, item in enumerate(head, start=1)
    ]
    matches = planner_llm.match_interests(query, prompt_candidates, limit)
    if matches is None:
        return None, False
    selected = []
    for index, evidence in matches:
        item = head[index - 1]
        item.reason += f" По теме: «{evidence}»."
        selected.append(item)
    tail = [item for item in ordered[len(head):] if item.interest_score > 0]
    for item in tail:
        item.reason += " В названии или описании есть слова по вашей теме."
    return sorted(selected, key=lambda item: -item.score) + tail, len(ordered) > len(head)


def recommend(
    db: Session, group: StudentGroup, first: date, last: date, *, scope: Scope,
    categories: list[str], timing: TimingPreference, query: str, limit: int, use_ai: bool,
) -> Plan:
    start, _ = day_bounds_msk(first)
    _, end = day_bounds_msk(last)
    now = utcnow()
    schedule = load_schedule(db, group, first, last, now)
    plan = Plan(schedule, has_query=bool(query.strip()))
    occurrences = _load_occurrences(db, start, end, now, scope)
    if schedule.state != "ready":
        plan.unverified = len(occurrences)
        return plan

    topics = [topic for part in _TOPIC_SEPARATOR.split(query) if (topic := _stems(part, query=True))]
    preferred_categories = {category.casefold() for category in categories}
    intervals = [(lesson.start_at, lesson.end_at) for lesson in schedule.classes]
    by_event: dict[str, Candidate] = {}
    for occurrence in occurrences:
        begins, ends, estimated = resolve_occurrence_interval(occurrence)
        if begins is None or ends is None or not begins < ends <= end:
            plan.unverified += 1
            continue
        if any(begins < lesson_end and lesson_start < ends for lesson_start, lesson_end in intervals):
            plan.conflicts += 1
            continue
        placement, score, reason = _classify(begins, ends, intervals)
        event = occurrence.event
        category = (event.organization.category or "").casefold() if event.organization else ""
        bonus = (25 if category in preferred_categories else 0) + (35 if timing == placement else 0)
        item = Candidate(occurrence, placement, reason, score + bonus, 0, estimated)
        previous = by_event.get(occurrence.event_id)
        if previous is None or _rank_key(item) < _rank_key(previous):
            by_event[occurrence.event_id] = item

    ordered = sorted(by_event.values(), key=_rank_key)
    plan.has_candidates = bool(ordered)
    if plan.has_query:
        for item in ordered:
            item.interest_score = _interest_score(item.occurrence.event, topics)
        if use_ai and ordered:
            selected, plan.partial_ai_scope = _match_ai(query, ordered, limit)
            if selected is not None:
                plan.ai_state = "used"
                plan.recommendations = selected[:limit]
                plan.estimated = sum(1 for item in plan.recommendations if item.estimated_end)
                return plan
            plan.ai_state = "fallback"
        ordered = sorted((item for item in ordered if item.interest_score > 0),
                         key=lambda item: (-item.interest_score, _rank_key(item)))
        for item in ordered:
            item.reason += " В названии или описании есть слова по вашей теме."
    plan.recommendations = ordered[:limit]
    plan.estimated = sum(1 for item in plan.recommendations if item.estimated_end)
    return plan
