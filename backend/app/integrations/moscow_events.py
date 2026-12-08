"""Read-only adapters for public Moscow event listings; no editorial text is copied."""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree

import httpx

# All entries handled here are modern Moscow dates (UTC+03:00 year-round).
_MOSCOW = timezone(timedelta(hours=3), "MSK")
_AFISHA = "https://www.mos.ru/api/newsfeed/v4/frontend/json/ru/afisha"
_MCHS_CALENDAR = "https://moscow.mchs.gov.ru/deyatelnost/press-centr/kalendar-sobytiy"
_VAO_SITE = "https://www.sev-izm.ru"
_VAO_PATH = "/mchs-po-vao-informiruet/"
_PAGE_SIZE = 50
_MAX_PAGES = 2
_MCHS_WINDOW_DAYS = 60
_PUBLIC_EVENT = re.compile(r"приглаша\w*|день открытых дверей|вход свободный|для всех желающих", re.I)
_NOT_PUBLIC = re.compile(r"\b(?:учени[ея]|тренировк\w*|служебн\w*|закрытое мероприятие)\b", re.I)
_CANCELLED = re.compile(r"мероприятие отменено|событие отменено|не состоится|встреча отменена", re.I)


@dataclass
class FeedEvent:
    title: str
    source_url: str
    start_at: datetime
    end_at: datetime | None = None
    location: str | None = None
    description: str | None = None
    registration_url: str | None = None
    category: str | None = None
    external_id: str | None = None
    all_day: bool = False


@dataclass
class FeedResult:
    source: str
    label: str
    events: list[FeedEvent]
    error: str | None = None


def _text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def _id(value: object) -> str | None:
    if type(value) is int and value > 0:
        return str(value)
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,19}", value):
        return value
    return None


def _local_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", value):
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.replace(tzinfo=_MOSCOW) if parsed.tzinfo is None else parsed.astimezone(_MOSCOW)
    except (ValueError, OverflowError):
        return None


def _get(client: httpx.Client, url: str, params: dict | None = None) -> httpx.Response:
    # The endpoints respond directly over HTTPS. Do not follow links or redirects from feed data.
    response = client.get(url, params=params, follow_redirects=False)
    response.raise_for_status()
    return response


def _afisha_event(row: dict, now: datetime) -> FeedEvent | None:
    event_id = _id(row.get("id"))
    title = _text(row.get("title"))
    if not event_id or not title or row.get("status") not in ("public", "public_ebs"):
        return None

    # date_from/date_to span the entire listing (possibly months). The occurrence
    # fields describe one actual session, not a range to expand into invented dates.
    start = _local_datetime(row.get("occurrence_date_from"))
    if start is None or start < now:
        return None
    end = _local_datetime(row.get("occurrence_date_to"))
    spheres = row.get("spheres")
    categories = [
        _text(item.get("title")) for item in spheres
        if isinstance(item, dict) and item.get("activated") == 1
    ] if isinstance(spheres, list) else []
    spots = row.get("spots")
    venues = {
        ", ".join(filter(None, (_text(spot.get("title")), _text(spot.get("address")))))
        for spot in spots if isinstance(spot, dict)
    } - {""} if isinstance(spots, list) else set()
    url = f"https://bilet.mos.ru/event/{event_id}/"
    return FeedEvent(
        title=title,
        source_url=url,
        start_at=start,
        end_at=end if end and end > start else None,
        location=next(iter(venues)) if len(venues) == 1 else None,
        registration_url=url if row.get("is_registration_active") == 1 else None,
        category="Концерты" if "Концерты" in categories else next(filter(None, categories), None),
        external_id=f"{event_id}:{int(start.timestamp())}",
    )


def _fetch_afisha(client: httpx.Client, now: datetime) -> list[FeedEvent]:
    events: dict[str | None, FeedEvent] = {}
    # The city's frontend uses this occurrence filter and category ID. The
    # separate concert query prevents exhibitions and recurring venue sessions
    # from crowding concerts out of the bounded general feed.
    local_now = now.astimezone(_MOSCOW)
    active = {">=occurrences.date_to": local_now.strftime("%Y-%m-%d %H:%M:%S")}
    for filters in (active, {**active, "spheres": [78299]}):
        for page in range(1, _MAX_PAGES + 1):
            payload = _get(client, _AFISHA, {
                "per-page": _PAGE_SIZE, "page": page, "expand": "spheres,spots",
                "filter": json.dumps(filters),
                # The general feed is newest-published, avoiding large blocks of
                # already-started recurring sessions; concerts favor nearest dates.
                **({"sort": "occurrences.date_from,-occurrences.date_to,id"} if "spheres" in filters else {}),
                "fields": "id,title,status,occurrence_date_from,occurrence_date_to,is_registration_active,spheres,spots",
            }).json()
            if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
                raise ValueError("В ответе афиши отсутствует список items")
            for row in payload["items"]:
                if isinstance(row, dict) and (event := _afisha_event(row, now)) is not None:
                    events.setdefault(event.external_id, event)
            meta = payload.get("_meta")
            if not isinstance(meta, dict) or not isinstance(meta.get("pageCount"), int) or meta["pageCount"] <= page:
                break
    return sorted(events.values(), key=lambda item: item.start_at)


def _calendar_datetime(day: object, clock: object, *, all_day: bool) -> datetime | None:
    if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return None
    try:
        event_date = date.fromisoformat(day)
        if all_day:
            return datetime.combine(event_date, time.min, _MOSCOW)
        if isinstance(clock, str) and re.fullmatch(r"\d{4}", clock):
            return datetime.combine(event_date, time(int(clock[:2]), int(clock[2:])), _MOSCOW)
    except ValueError:
        pass
    return None


def _fetch_mchs_calendar(client: httpx.Client, now: datetime) -> list[FeedEvent]:
    first = now.astimezone(_MOSCOW).date()
    last = first + timedelta(days=_MCHS_WINDOW_DAYS)
    rows = _get(client, f"{_MCHS_CALENDAR}/events", {"start": first.isoformat(), "end": last.isoformat()}).json()
    if not isinstance(rows, list):
        raise ValueError("В ответе календаря МЧС отсутствует список событий")
    events: dict[str | None, FeedEvent] = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("yearly") is not False:
            continue
        event_id = _id(row.get("id"))
        title, location, body = map(_text, (row.get("title"), row.get("location"), row.get("text")))
        details = f"{title} {body}"
        # The public calendar mixes anniversaries with events. Require both an
        # attendable venue and evidence that this is an invitation to the public.
        if (not event_id or not title or not location or not _PUBLIC_EVENT.search(details)
                or _NOT_PUBLIC.search(title) or _CANCELLED.search(details)):
            continue
        all_day = row.get("allDay") is True
        start = _calendar_datetime(row.get("start"), row.get("startTime"), all_day=all_day)
        if start is None or start.date() >= last or (start.date() < first if all_day else start < now):
            continue
        end = _calendar_datetime(row.get("end"), row.get("endTime"), all_day=all_day)
        if all_day and end and end >= start and end.date() < date.max:
            # The public calendar's last all-day date is inclusive.
            end += timedelta(days=1)
        event = FeedEvent(title, _MCHS_CALENDAR, start, end if end and end > start else None,
                          location=location, category="МЧС", external_id=event_id, all_day=all_day)
        events.setdefault(event.external_id, event)
    return sorted(events.values(), key=lambda item: item.start_at)


_MONTHS = {
    month: number for number, month in enumerate(
        "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), 1
    )
}
_NOTICE_DAY = re.compile(rf"\b(\d{{1,2}})\s+({'|'.join(_MONTHS)})(?:\s+(\d{{4}})(?:\s+года)?)?\b", re.I)
_NOTICE_CLOCK = re.compile(r"\b(?:в|начало\s*[:—–-]?)\s*(\d{1,2})[:.](\d{2})\b", re.I)
_NOTICE_PLACE = re.compile(
    r"\b(?:на территории|по адресу\s*:|место проведения\s*:)\s*(.+?)"
    r"(?=\s*(?:[.!;]\s+)?(?:начинаем|начало|вход|на мероприятии)\b|$)", re.I,
)
_NOTICE_LINK = re.compile(r"https://(?:www\.)?sev-izm\.ru/mchs-po-vao-informiruet/([1-9][0-9]{0,19})/?")


def _vao_event(item: ElementTree.Element, now: datetime) -> FeedEvent | None:
    link = _NOTICE_LINK.fullmatch(item.findtext("link", "").strip())
    title = _text(item.findtext("title"))
    text = _text(item.findtext("description"))
    if (not link or not title or not _PUBLIC_EVENT.search(f"{title} {text}")
            or _CANCELLED.search(f"{title} {text}") or _NOT_PUBLIC.search(title)
            or re.search(r"на (?:работу|службу)|ваканси\w*|опрос\w*", title, re.I)):
        return None

    # RSS pubDate is never the event date. Only consider notices whose title or
    # short description actually contains a single date, clock and Moscow venue.
    day_matches = [match for part in (title, text) for match in _NOTICE_DAY.finditer(part)]
    if not day_matches or len({(int(match[1]), match[2].lower()) for match in day_matches}) != 1:
        return None
    explicit_years = {int(match[3]) for match in day_matches if match[3]}
    if len(explicit_years) > 1:
        return None
    times = {(int(match[1]), int(match[2])) for match in _NOTICE_CLOCK.finditer(f"{title} {text}")}
    place = _NOTICE_PLACE.search(text)
    if len(times) != 1 or not place:
        return None
    venue = place[1].strip(" .;")
    if (not re.search(r"\b(?:москв[аеыу]|московск[а-я]+)\b", f"{title} {venue}", re.I)
            or re.search(r"московск\w* област\w*|подмосковь\w*", venue, re.I)):
        return None
    try:
        published = parsedate_to_datetime(item.findtext("pubDate", ""))
        if published.utcoffset() is None:
            return None
        published_day = published.astimezone(_MOSCOW).date()
        first_match = day_matches[0]
        event_time = time(*next(iter(times)))
        # An omitted year is only safe if there is a unique near-term date
        # after publication; the current year's November is not always correct.
        dates = []
        for year in explicit_years or {published_day.year, published_day.year + 1}:
            try:
                candidate = date(year, _MONTHS[first_match[2].lower()], int(first_match[1]))
            except ValueError:
                continue
            if timedelta(0) <= candidate - published_day <= timedelta(days=_MCHS_WINDOW_DAYS):
                dates.append(candidate)
    except (ValueError, TypeError, OverflowError):
        return None
    if len(dates) != 1:
        return None
    start = datetime.combine(dates[0], event_time, _MOSCOW)
    if not now <= start < now + timedelta(days=_MCHS_WINDOW_DAYS):
        return None
    event_id = link[1]
    return FeedEvent(title, f"{_VAO_SITE}{_VAO_PATH}{event_id}/", start,
                     location=venue, category="МЧС", external_id=event_id)


def _fetch_mchs_vao(client: httpx.Client, now: datetime) -> list[FeedEvent]:
    content = _get(client, f"{_VAO_SITE}{_VAO_PATH}rss/").content
    # This feed is UTF-8 RSS and does not require a DTD or custom entities.
    if len(content) > 1_000_000 or b"<!DOCTYPE" in content.upper() or b"\0" in content:
        raise ValueError("Неподдерживаемый формат RSS МЧС по ВАО")
    try:
        channel = ElementTree.fromstring(content).find("channel")
    except ElementTree.ParseError as exc:
        raise ValueError("Некорректный RSS МЧС по ВАО") from exc
    if channel is None:
        raise ValueError("В ответе RSS МЧС по ВАО отсутствует канал")
    events: dict[str | None, FeedEvent] = {}
    for item in channel.findall("item")[:25]:
        if (event := _vao_event(item, now)) is not None:
            events.setdefault(event.external_id, event)
    return sorted(events.values(), key=lambda item: item.start_at)


def fetch_moscow_events(client: httpx.Client, now: datetime) -> Iterable[FeedResult]:
    """Yield one result per source. A source failure does not block the next source."""
    # Match this backend's convention for naive UTC timestamps at the boundary.
    if now.utcoffset() is None:
        now = now.replace(tzinfo=timezone.utc)
    for source, label, fetch in (
        ("mos_ru", "Афиша Москвы (mos.ru)", _fetch_afisha),
        ("moscow_mchs", "МЧС Москвы — календарь", _fetch_mchs_calendar),
        ("moscow_mchs_vao", "МЧС по ВАО — Северное Измайлово", _fetch_mchs_vao),
    ):
        try:
            events = fetch(client, now)
        except httpx.HTTPStatusError as exc:
            yield FeedResult(source, label, [], f"HTTP {exc.response.status_code}")
        except httpx.HTTPError as exc:
            yield FeedResult(source, label, [], type(exc).__name__)
        except ValueError as exc:
            yield FeedResult(source, label, [], str(exc))
        else:
            yield FeedResult(source, label, events)
