"""Official Moscow Polytech calendars, public student channels and optional VK API."""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit
from xml.etree import ElementTree

import httpx

from .moscow_events import FeedEvent, FeedResult

MSK = timezone(timedelta(hours=3), "MSK")
POLYTECH = "https://mospolytech.ru"
EVENTS_URL = POLYTECH + "/events/"
OPEN_DAYS_URL = POLYTECH + "/postupayushchim/dni-otkrytykh-dverey/"
PROJECTS_URL = "https://projects.mospolytech.ru/cpd_mospolytech"
VK_API = "https://api.vk.com/method/"
# Datacenter IPs are sometimes blocked by mospolytech.ru. When set, official
# pages are read through a text proxy that returns the original HTML.
READER_PROXY = os.environ.get("POLYTECH_READER_PROXY", "").strip()

# Публичные сообщества из проверенного каталога объединений и справочника профбюро.
# Keep IDs stable for previously imported sources.
_VK_COMMUNITIES = (
    ("vk_moscow_polytech", "moscowpolytech", "Московский Политех — VK", None),
    ("vk_campus_afisha", "afishamospolytech", "Афиша внеучебки Московского Политеха", "Студенческая жизнь"),
    ("vk_campus_profkom", "profkommospolytech", "ПРОФКА · Профсоюз Московского Политеха", "Студенческая жизнь"),
    ("vk_campus_osa", "osomospolytech", "Объединённый совет обучающихся", "Студенческая жизнь"),
    ("vk_campus_fit", "fitmospolytech", "Профбюро факультета информационных технологий", "Студенческая жизнь"),
    ("vk_campus_eam", "eam_faculty", "Профбюро факультета экономики и управления", "Студенческая жизнь"),
    ("vk_campus_media", "vshpim", "Профбюро ВШПиМ", "Студенческая жизнь"),
    ("vk_campus_transport", "tfaculty", "Профбюро Транспортного факультета", "Студенческая жизнь"),
    ("vk_campus_volunteer", "volunteer_mp", "Волонтерский центр Московского Политеха", "Волонтёрство"),
    ("vk_campus_boardgames", "playpolytech", "Клуб настольных игр «Полигранник»", "Клубы"),
    ("vk_campus_sailing", "yachtclubmp", "Яхт-клуб Московского Политеха", "Спорт"),
    ("vk_campus_media_center", "mospolymedia", "Политех Медиа", "Клубы"),
    ("vk_campus_teams", "somospolytech", "Студенческие отряды Московского Политеха", "Студенческая жизнь"),
    ("vk_campus_dance", "dancelab_mospolytech", "Лаборатория танца Московского Политеха", "Клубы"),
    ("vk_campus_training", "tc_swipe", "Тренинг-центр SWIPE", "Клубы"),
    ("vk_campus_dorms", "obshagiMP", "Студенческие советы общежитий", "Студенческая жизнь"),
    ("vk_campus_starosta", "starostatmospolytech", "Старостат Московского Политеха", "Студенческая жизнь"),
    ("vk_campus_curators", "kuratortv", "Кураторы Московского Политеха", "Студенческая жизнь"),
    ("vk_campus_science", "sno.mospolytech", "Студенческое научное общество", "Наука"),
    ("vk_campus_union", "spsofnx", "Студенческий профсоюзный союз", "Студенческая жизнь"),
    ("vk_campus_illusions", "illusion_house", "Дом иллюзий Московского Политеха", "Клубы"),
    ("vk_campus_freedance", "freedanceum", "Freedance Московского Политеха", "Клубы"),
)
_TELEGRAM_CHANNELS = (
    ("mospolytech", "Московский Политех", None),
    ("profkommospolytech", "ПРОФКА · Профсоюз Московского Политеха", "Студенческая жизнь"),
    ("osomospolytech", "Объединённый совет обучающихся", "Студенческая жизнь"),
    ("volunteer_mp", "Волонтерский центр Московского Политеха", "Волонтёрство"),
    ("playpolytech", "Клуб настольных игр «Полигранник»", "Клубы"),
    ("mospolymedia", "Политех Медиа", "Клубы"),
    ("so_mospolytech", "Студенческие отряды Московского Политеха", "Студенческая жизнь"),
    ("cckmospolytech", "Центр карьеры Московского Политеха", "Карьера"),
    ("tm_mospolytech", "Творческая мастерская Московского Политеха", "Клубы"),
    ("vocalmospolytech", "Вокальный ансамбль Московского Политеха", "Клубы"),
    ("bcmpu", "Стартап-клуб Московского Политеха", "Клубы"),
    ("snomospolytech", "Студенческое научное общество", "Наука"),
)

_MONTH_NAMES = (
    "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
)
_MONTH = "|".join(_MONTH_NAMES)
_CLOCK = r"\d{1,2}:\d{2}"
_FULL_DAY = re.compile(rf"(?P<day>\d{{1,2}}) (?P<month>{_MONTH}) (?P<year>20\d{{2}})", re.I)
_OPEN_DAY = re.compile(_FULL_DAY.pattern + rf"(?: в (?P<clock>{_CLOCK}))?", re.I)
# Accept a date in the lead only when it introduces a scheduled occurrence. Do not
# search arbitrary text (which includes application deadlines, results, etc.).
_ANNOUNCEMENT = re.compile(
    rf"^(?P<from>с )?(?P<day>\d{{1,2}})(?: *(?P<separator>[–—-]|и|по) *(?P<last>\d{{1,2}}))? "
    rf"(?P<month>{_MONTH})(?: (?P<year>20\d{{2}})(?: года)?)?"
    rf"(?: в (?P<clock>{_CLOCK}))?(?: (?P<where>в (?:[^.!?()«»]|\([^()]{{1,100}}\)|«[^«»]{{1,90}}»){{1,240}}?))? "
    r"(?P<verb>пройд[её]т|пройдут|состоится|состоятся) (?P<what>[^.!?]+)", re.I,
)
_EVENT_PATH = re.compile(r"/events/[a-z0-9-]+/")
_LOCATION = re.compile(r"^Место проведения:\s*", re.I)
_REGISTER = re.compile(r"^(?:зарегистрироваться|регистрация|подать заявку|записаться)\b", re.I)
_NOT_SCHEDULED = re.compile(
    r"\b(?:отмен[а-яё]*|перенес[а-яё]*|перенос[а-яё]*|не (?:состо[а-яё]+|пройд[а-яё]+))\b", re.I,
)
_VOID_TAGS = frozenset("area base br col embed hr img input link meta param source track wbr".split())


@dataclass
class FeedProject:
    title: str
    source_url: str
    external_id: str | None = None
    description: str | None = None
    category: str | None = None
    application_url: str | None = None


@dataclass
class ProjectFeedResult:
    source: str
    label: str
    projects: list[FeedProject]
    error: str | None = None
    partial: bool = False


class _SourceError(ValueError):
    pass


@dataclass
class _Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[_Node | str] = field(default_factory=list)

    def has_class(self, name: str) -> bool:
        return name in self.attrs.get("class", "").split()

    def walk(self) -> Iterator[_Node]:
        for child in self.children:
            if isinstance(child, _Node):
                yield child
                yield from child.walk()

    def first_class(self, name: str) -> _Node | None:
        return next((n for n in self.walk() if n.has_class(name)), None)

    def raw_text(self) -> str:
        if self.tag in {"style", "noscript", "svg"}:
            return ""
        if self.tag == "script":
            return ""
        text = "".join(c if isinstance(c, str) else c.raw_text() for c in self.children)
        return f" {text} " if self.tag in {"div", "p", "br", "li", "h1", "h2", "section"} else text

    def text(self) -> str:
        return _clean(self.raw_text())


class _Markup(HTMLParser):
    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("")
        self.stack = [self.root]
        self.feed(source)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = _Node(tag, {key: value or "" for key, value in attrs})
        self.stack[-1].children.append(node)
        if tag not in _VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def _clean(value: str) -> str:
    return " ".join(value.split())


def _text(node: _Node | None) -> str:
    return node.text() if node is not None else ""


def _http_link(base: str, href: str) -> str | None:
    if not href.strip() or href.lstrip().startswith("#"):
        return None
    try:
        target = urljoin(base, href.strip())
        parts = urlsplit(target)
    except ValueError:
        return None
    if parts.scheme in {"http", "https"} and parts.hostname and not parts.username and not parts.password:
        return target
    return None


def _registration(node: _Node, base: str) -> str | None:
    for link in node.walk():
        if link.tag == "a" and _REGISTER.match(link.text()):
            if target := _http_link(base, link.attrs.get("href", "")):
                return target
    return None


def _html(client: httpx.Client, url: str) -> _Node:
    # Do not follow off-site redirects, login pages or robots-disallowed pagination.
    try:
        response = client.get(url, follow_redirects=False)
        response.raise_for_status()
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError):
        if not READER_PROXY:
            raise
        response = client.get(READER_PROXY.rstrip("/") + "/" + url, follow_redirects=False,
                              headers={"X-Return-Format": "html"}, timeout=httpx.Timeout(40, connect=10))
        response.raise_for_status()
    return _Markup(response.text).root


def _moment(match: re.Match[str], year: int) -> datetime:
    month = _MONTH_NAMES.index(match["month"].casefold()) + 1
    at = time.fromisoformat(match["clock"].zfill(5)) if match["clock"] else time.min
    return datetime.combine(date(year, month, int(match["day"])), at, MSK)


def _upcoming(start: datetime, now: datetime, *, all_day: bool = False) -> bool:
    return start.date() >= now.astimezone(MSK).date() if all_day else start >= now


def _open_days(client: httpx.Client, now: datetime) -> list[FeedEvent]:
    root = _html(client, OPEN_DAYS_URL)
    main = next((n for n in root.walk() if n.tag == "main"), None)
    if main is None or not any(n.tag == "h1" and "дни открытых дверей" in n.text().casefold() for n in main.walk()):
        raise _SourceError("Не найдена страница дней открытых дверей")
    events: dict[str, FeedEvent] = {}
    cards = [n for n in main.walk() if n.has_class("card-date")]
    invalid = 0
    for card in cards:
        schedule = _text(card.first_class("numerical-item"))
        if not (match := _OPEN_DAY.fullmatch(schedule)):
            invalid += 1
            continue
        location = _LOCATION.sub("", _text(card.first_class("card-date__text")))
        title = _text(card.first_class("card-date__title")) or "День открытых дверей Московского Политеха"
        if _NOT_SCHEDULED.search(f"{title} {location}"):
            continue
        try:
            start = _moment(match, int(match["year"]))
        except ValueError:
            invalid += 1
            continue
        all_day = not match["clock"]
        if not _upcoming(start, now, all_day=all_day):
            continue
        registration_url = _registration(card, OPEN_DAYS_URL)
        card_id = parse_qs(urlsplit(registration_url).query).get("id", [None])[0] if registration_url else None
        element_id = card.attrs.get("id", "")
        external_id = card_id or element_id or start.isoformat()
        events[external_id] = FeedEvent(
            title=title, source_url=f"{OPEN_DAYS_URL}#{element_id}" if element_id else OPEN_DAYS_URL,
            start_at=start, location=location or None, registration_url=registration_url,
            category="Дни открытых дверей", external_id=external_id, all_day=all_day,
        )
    if not cards or invalid == len(cards):
        raise _SourceError("Не удалось подтвердить расписание дней открытых дверей")
    return list(events.values())


def _official_event(page: _Node, url: str, now: datetime) -> FeedEvent | None:
    title = _text(page.first_class("news-detail-head__title"))
    body = page.first_class("news-detail-body__wrap")
    if not title or body is None:
        raise _SourceError("Не найдена публикация Московского Политеха")
    text = body.text()
    if _NOT_SCHEDULED.search(f"{title} {text[:500]}") or not (match := _ANNOUNCEMENT.match(text[:600])):
        return None
    if bool(match["from"]) != ((match["separator"] or "").casefold() == "по"):
        return None
    if re.match(r"(?:при[её]м заявок|регистрация|подача заявок|отбор заявок)\b", match["what"], re.I):
        return None
    # A missing year is accepted only when the edition year is explicit in the
    # event's own name and matches publication context. Never substitute post date.
    if match["year"]:
        year = int(match["year"])
    else:
        published = _FULL_DAY.fullmatch(_text(page.first_class("news-detail-head__date")))
        if not published or not re.search(rf"(?<!\d){published['year']}(?!\d)", match["what"]):
            return None
        year = int(published["year"])
    try:
        start = _moment(match, year)
        last_day = int(match["last"] or match["day"])
        if last_day < start.day or (match["clock"] and match["last"]):
            return None
        if (match["separator"] or "").casefold() == "и" and last_day != start.day + 1:
            return None  # A discontinuous event cannot be represented as one date range.
        all_day = not match["clock"]
        end = start.replace(day=last_day) + timedelta(days=1) if all_day and match["last"] else None
    except ValueError:
        return None
    if not _upcoming(start, now, all_day=all_day):
        return None
    return FeedEvent(
        title=title, source_url=url, start_at=start, end_at=end, all_day=all_day,
        location=match["where"], description=text[:1800], registration_url=_registration(body, url),
        external_id=urlsplit(url).path.strip("/").split("/")[-1],
    )


def _official_events(client: httpx.Client, now: datetime) -> tuple[list[FeedEvent], str | None]:
    root = _html(client, EVENTS_URL)
    listing = next((n for n in root.walk() if n.attrs.get("id") == "ajax-pager"), None)
    if listing is None:
        raise _SourceError("Не найдена лента событий Московского Политеха")
    paths: dict[str, None] = {}
    for link in listing.walk():
        if link.tag != "a" or not link.has_class("card-news-wide__link"):
            continue
        target = _http_link(EVENTS_URL, link.attrs.get("href", ""))
        if not target:
            continue
        parts = urlsplit(target)
        if parts.netloc == "mospolytech.ru" and _EVENT_PATH.fullmatch(parts.path):
            paths[parts.path] = None
    events = []
    failed = 0
    for path in list(paths)[:12]:
        url = POLYTECH + path
        try:
            if event := _official_event(_html(client, url), url, now):
                events.append(event)
        except (httpx.HTTPError, _SourceError) as exc:
            failed += 1
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {401, 403, 429}:
                break
    error = f"Не удалось проверить публикации Московского Политеха: {failed}" if failed else None
    return events, error


def _vk_call(client: httpx.Client, method: str, token: str, **params: str) -> dict:
    # POST keeps the secret out of request URLs. Do not echo API error text or
    # exception messages (the upstream is allowed to echo request parameters).
    try:
        response = client.post(VK_API + method, data={**params, "access_token": token, "v": "5.199"},
                               follow_redirects=False)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise _SourceError(f"VK API недоступен ({type(exc).__name__})") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("response"), dict):
        raise _SourceError("VK API отклонил запрос или вернул неожиданный формат")
    return payload["response"]


_VK_LINK = re.compile(r"https?://(?:www\.|m\.)?vk\.(?:com|ru)/event([1-9]\d*)\b", re.I)
_POST_DATE = re.compile(
    rf"(?<!\d)(?P<day>\d{{1,2}})(?:\s+"
    rf"(?P<month>{_MONTH})(?:\s+(?P<year>20\d{{2}})(?:\s+года)?)?"
    r"|\.(?P<numeric_month>\d{2})(?:\.(?P<numeric_year>20\d{2}))?)(?![\w/]|\.\d)", re.I,
)
_POST_CLOCK = re.compile(rf"(?<!\d)(?P<start>{_CLOCK})(?:\s*[–—-]\s*(?P<end>{_CLOCK}))?(?!\d)")
_POST_INVITE = re.compile(
    r"\b(?:приглаша\w*|жд[её]м|состо(?:ится|ятся)|пройд[её](?:т|ут)|приходи\w*|"
    r"встретимся|провед[её]м|увидимся)\b", re.I,
)
_POST_DEADLINE = re.compile(
    r"\b(?:до|дедлайн|при[её]м заявок|подать заявку|зарегистрир\w*|регистраци\w*|записаться|"
    r"подвести итоги|объяв\w*|опублику\w*|перенесли)\b", re.I,
)
_POST_PLACE = re.compile(r"^(?:📍\s*|(?:место(?: проведения)?|адрес|где)\s*[:—–-]\s*)", re.I)
_POST_DATE_LABEL = re.compile(r"^(?:[📅📆🗓⏰🕒]\ufe0f?\s*|(?:дата|когда|начало)\s*[:—–-]\s*)", re.I)
_POST_RANGE = re.compile(
    rf"\bс (?P<day>\d{{1,2}}) по (?P<last>\d{{1,2}}) (?P<month>{_MONTH})(?: (?P<year>20\d{{2}}))?", re.I,
)
_POST_LOCATION_INLINE = re.compile(r"(?:\s+[—–]\s+в\s+|\s+по адресу:\s*)(.+)$", re.I)
_POST_REGISTRATION = re.compile(r"регистрац|регистрируй|зарегистрир|записаться|подать заявку", re.I)
_POST_RECAP = re.compile(r"фотоотч[её]т|видеоотч[её]т|подводим итоги|как (?:это было|прош[её]л|прошла)", re.I)


def _post_day(match: re.Match[str], published: datetime) -> date | None:
    month = int(match["numeric_month"]) if match["numeric_month"] else _MONTH_NAMES.index(match["month"].casefold()) + 1
    year = match["year"] or match["numeric_year"]
    for candidate_year in (int(year),) if year else (published.year, published.year + 1):
        try:
            day = date(candidate_year, month, int(match["day"]))
        except ValueError:
            continue
        if 0 <= (day - published.date()).days <= 180:
            return day
    return None


def _post_announcement(
    text: str, url: str, published: datetime, now: datetime, category: str | None,
    registration: str | None = None,
) -> FeedEvent | None:
    lines = [_clean(line) for line in text[:6000].splitlines() if line.strip()]
    if not lines or _NOT_SCHEDULED.search(" ".join(lines)[:1000]) or _POST_RECAP.search(lines[0]):
        return None
    candidates: list[tuple[date, str | None, str | None, int]] = []
    labelled_clock: str | None = None
    for line in lines:
        if (range_match := _POST_RANGE.search(line)) and _POST_INVITE.search(line) and not _POST_DEADLINE.search(line):
            try:
                day = date(int(range_match["year"] or published.year),
                           _MONTH_NAMES.index(range_match["month"].casefold()) + 1, int(range_match["day"]))
            except ValueError:
                day = None
            if day and 0 <= (day - published.date()).days <= 180:
                candidates.append((day, None, None, 1))
            continue
        labelled = _POST_DATE_LABEL.match(line)
        if (labelled or re.match(r"^(?:время|начало)\s*[:—–-]", line, re.I)) and not _POST_DATE.search(line):
            if not _POST_DEADLINE.search(line) and (clock := _POST_CLOCK.search(line)):
                labelled_clock = clock["start"]
        for match in _POST_DATE.finditer(line):
            tail = line[match.end():]
            head = line[:match.start()]
            if _POST_DEADLINE.search(head) or re.match(r"\s*[–—-]\s*\d", tail) or re.search(r"\d\s*(?:[—–-]|по)\s*$", head):
                continue
            # A date in ordinary copy must be part of an invitation; an explicit
            # date row can also carry a date but reminders/deadlines cannot.
            leading = not head.strip(" \t📅📆🗓⏰🕒📌🔹•\ufe0f")
            clock = _POST_CLOCK.search(tail)
            invitation = _POST_INVITE.search(line)
            if not (labelled or invitation or (leading and clock)):
                continue
            if (not invitation and _POST_DEADLINE.search(tail)) or (day := _post_day(match, published)) is None:
                continue
            candidates.append((day, clock["start"] if clock else None, clock["end"] if clock else None,
                               2 if labelled else 1))
    if not candidates or len({row[0] for row in candidates}) != 1:
        return None
    day, start_text, end_text, _ = max(candidates, key=lambda row: (bool(row[1]), bool(row[2]), row[3]))
    start_text = start_text or labelled_clock
    try:
        start = datetime.combine(day, time.fromisoformat(start_text.zfill(5)) if start_text else time.min, MSK)
        end = datetime.combine(day, time.fromisoformat(end_text.zfill(5)), MSK) if end_text else None
    except ValueError:
        return None
    if not _upcoming(start, now, all_day=not start_text) and not (end and end > now):
        return None
    title = re.sub(r"^[^\w«]+", "", lines[0]).strip()
    if len(title) < 6:
        return None
    location = next((line[match.end():] for line in lines if (match := _POST_PLACE.match(line))), None)
    if not location:
        location = next((match[1].rstrip(".") for line in lines if _POST_DATE.search(line)
                         and (match := _POST_LOCATION_INLINE.search(line))), None)
    if not registration:
        registration = next((_http_link(url, match[0].rstrip(".,;)")) for line in lines
                             if _POST_REGISTRATION.search(line) and (match := re.search(r"https?://[^\s<>]+", line))), None)
    return FeedEvent(title=title[:250], source_url=url, start_at=start,
                     end_at=end if end and end > start else None, all_day=start_text is None,
                     location=location or None, description="\n\n".join(lines)[:1800],
                     registration_url=registration, category=category, external_id=url.rsplit("/", 1)[-1])


def _post_markup(node: _Node, *, with_links: bool = False) -> str:
    if node.tag in {"script", "style", "svg"}:
        return ""
    if node.tag == "br":
        return "\n"
    content = "".join(child if isinstance(child, str) else _post_markup(child, with_links=with_links) for child in node.children)
    if with_links and node.tag == "a" and (href := node.attrs.get("href", "")).startswith(("https://", "http://")):
        return f"{content} {href} "
    return f"\n{content}\n" if node.tag in {"div", "p", "li"} else content


def _telegram_events(client: httpx.Client, now: datetime, channel: str, category: str | None) -> list[FeedEvent]:
    url = f"https://t.me/s/{channel}"
    root = _html(client, url)
    posts = {node.attrs["data-post"]: node for node in root.walk()
             if node.has_class("tgme_widget_message") and re.fullmatch(rf"{re.escape(channel)}/[1-9]\d*", node.attrs.get("data-post", ""), re.I)}
    if not posts:
        raise _SourceError("Публичная лента Telegram не вернула публикации")
    events = []
    for key, post in posts.items():
        body = post.first_class("tgme_widget_message_text")
        stamp = next((node.attrs.get("datetime") for node in post.walk() if node.tag == "time"), None)
        if not body or not stamp:
            continue
        try:
            published = datetime.fromisoformat(stamp)
        except ValueError:
            continue
        if published.utcoffset() is None:
            continue
        registration = next((_http_link(url, match[0].rstrip(".,;)")) for line in _post_markup(body, with_links=True).splitlines()
                             if _POST_REGISTRATION.search(line) and (match := re.search(r"https?://[^\s<>]+", line))), None)
        event = _post_announcement(_post_markup(body), f"https://t.me/{key}", published.astimezone(MSK), now, category, registration)
        if event:
            events.append(event)
    return events


def _vk_time(value: object) -> datetime | None:
    if type(value) is not int or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value, MSK)
    except (ValueError, OverflowError, OSError):
        return None


def _vk_events(client: httpx.Client, now: datetime, token: str, domain: str, category: str | None) -> tuple[list[FeedEvent], str | None]:
    payload = _vk_call(client, "wall.get", token, domain=domain, count="100", filter="owner")
    posts = payload.get("items")
    if not isinstance(posts, list):
        raise _SourceError("VK API не вернул записи сообщества")
    ids: dict[str, None] = {}
    announcements = []
    for post in posts:
        if not isinstance(post, dict):
            continue
        text = post.get("text")
        links = [text] if isinstance(text, str) else []
        attachments = post.get("attachments")
        if isinstance(attachments, list):
            for attachment in attachments:
                link = attachment.get("link") if isinstance(attachment, dict) else None
                if isinstance(link, dict) and isinstance(link.get("url"), str):
                    links.append(link["url"])
        post_events = dict.fromkeys(event_id for link in links for event_id in _VK_LINK.findall(link))
        ids.update(post_events)
        owner, post_id = post.get("owner_id"), post.get("id")
        published = _vk_time(post.get("date"))
        if type(owner) is int and owner < 0 and type(post_id) is int and post_id > 0 and published and isinstance(text, str):
            if event := _post_announcement(text, f"https://vk.com/wall{owner}_{post_id}", published, now, category):
                announcements.append((event, post_events))
    if not ids:
        return [event for event, _ in announcements], None
    requested = set(list(ids)[:50])
    try:
        groups = _vk_call(client, "groups.getById", token,
                          group_ids=",".join(sorted(requested)), fields="start_date,finish_date,place,description")
        if not isinstance(groups.get("groups"), list):
            raise _SourceError("VK API не вернул карточки событий")
    except _SourceError as exc:
        return [event for event, _ in announcements], str(exc)
    events: dict[str, FeedEvent] = {}
    for group in groups["groups"]:
        if not isinstance(group, dict) or group.get("type") != "event" or group.get("is_closed") != 0:
            continue
        event_id = str(group.get("id"))
        title = group.get("name")
        start = _vk_time(group.get("start_date"))
        end = _vk_time(group.get("finish_date"))
        if event_id not in requested or not isinstance(title, str) or not title.strip() or not start or start < now:
            continue
        description = group.get("description")
        if _NOT_SCHEDULED.search(f"{title} {description or ''}"):
            continue
        place = group.get("place")
        address = place.get("address") or place.get("title") if isinstance(place, dict) else None
        events[event_id] = FeedEvent(
            title=_clean(title), source_url=f"https://vk.com/event{event_id}", start_at=start,
            end_at=end if end and end > start else None, external_id=event_id,
            location=_clean(address) if isinstance(address, str) else None,
            description=_clean(description)[:1800] if isinstance(description, str) else None,
            category=category,
        )
    return [*events.values(), *(event for event, linked in announcements if not events.keys() & linked.keys())], None


def fetch_campus_events(client: httpx.Client, now: datetime, *, vk_token: str = "") -> Iterable[FeedResult]:
    """Read sources independently; university, club and union channels also work without VK credentials."""
    if now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    sources: list[tuple[str, str, Callable[[], list[FeedEvent] | tuple[list[FeedEvent], str | None]]]] = [
        ("moscow_polytech_events", "Московский Политех — события", lambda: _official_events(client, now)),
        ("moscow_polytech_open_days", "Московский Политех — дни открытых дверей", lambda: _open_days(client, now)),
    ]
    if token := vk_token.strip():
        for source, domain, label, category in _VK_COMMUNITIES:
            sources.append((source, label, lambda domain=domain, category=category:
                            _vk_events(client, now, token, domain, category)))
    for channel, label, category in _TELEGRAM_CHANNELS:
        sources.append((f"telegram_{channel}", label, lambda channel=channel, category=category:
                        _telegram_events(client, now, channel, category)))
    for source, label, load in sources:
        try:
            loaded = load()
            events, error = loaded if isinstance(loaded, tuple) else (loaded, None)
            yield FeedResult(source=source, label=label, events=events, error=error)
        except (httpx.HTTPError, _SourceError) as exc:
            detail = str(exc) if isinstance(exc, _SourceError) else type(exc).__name__
            yield FeedResult(source=source, label=label, events=[], error=detail)


_PROJECT_ORIGIN = "https://projects.mospolytech.ru"
_PROJECT_SITEMAP = _PROJECT_ORIGIN + "/sitemap-store.xml"
_PROJECT_BATCH = 40
_SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
_SEMESTER = re.compile(
    r"\bна (осенний|весенний) семестр (20\d{2})\s*[-–—/]\s*(20\d{2}) учебного года\b", re.I,
)
_STORE_RECORD = re.compile(r"t_store_init\(\s*['\"](\d+)['\"]\s*,\s*options\s*\)")


def _project_store(page: _Node, now: datetime) -> str:
    heading = _text(page.first_class("t119__preface"))
    match = _SEMESTER.search(heading)
    if not match or "проектная деятельность" not in heading.casefold():
        raise _SourceError("Не подтвержден семестр официальной витрины проектов")
    season, first, second = match.groups()
    if int(second) != int(first) + 1:
        raise _SourceError("Не распознан учебный год витрины проектов")
    local = now.astimezone(MSK)
    # Conservative academic-season windows, not project or application dates.
    current = ((local.year == int(first) and local.month >= 9) or (local.year == int(second) and local.month == 1)
               if season.casefold() == "осенний" else local.year == int(second) and 2 <= local.month <= 6)
    if not current:
        raise _SourceError("Официальная витрина не подтверждает каталог на текущий семестр")
    records = set()
    for node in page.walk():
        if node.tag != "script":
            continue
        for script in node.children:
            if isinstance(script, str):
                records.update(_STORE_RECORD.findall(script))
    if len(records) != 1:
        raise _SourceError("Не распознан блок официальной витрины проектов")
    return records.pop()


def _project_sitemap(client: httpx.Client, store: str) -> dict[str, str]:
    response = client.get(_PROJECT_SITEMAP, follow_redirects=False)
    response.raise_for_status()
    content = response.content
    if len(content) > 512_000 or b"<!DOCTYPE" in content.upper():
        raise _SourceError("Неподдерживаемый формат карты проектов")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError:
        raise _SourceError("Не удалось прочитать карту проектов") from None
    entries: dict[str, str] = {}
    pattern = re.compile(rf"/tproduct/{store}-([1-9]\d*)-[a-z0-9-]+")
    if root.tag != _SITEMAP_NS + "urlset":
        raise _SourceError("Не распознана карта проектов")
    for node in root.findall(f"{_SITEMAP_NS}url/{_SITEMAP_NS}loc"):
        if not node.text or not (target := _http_link(_PROJECT_ORIGIN, node.text)):
            continue
        parts = urlsplit(target)
        if parts.netloc == "projects.mospolytech.ru" and (match := pattern.fullmatch(parts.path)):
            entries[match[1]] = _PROJECT_ORIGIN + parts.path
    if not entries:
        raise _SourceError("В карте сайта не найдены карточки текущей витрины проектов")
    return entries


def _project_card(page: _Node, product_id: str, url: str) -> FeedProject:
    product = next((n for n in page.walk() if n.has_class("t-store__product-snippet")
                    and n.attrs.get("data-product-uid") == product_id), None)
    title = _text(product.first_class("js-store-prod-name")) if product else ""
    if not product or not title:
        raise _SourceError("Не удалось подтвердить карточку проекта")
    return FeedProject(
        title=title, source_url=url, external_id=product_id,
        description=_text(product.first_class("js-store-prod-text"))[:2400] or None,
        category=_text(product.first_class("t-store__prod-popup__brand")) or None,
        application_url=_registration(product, url),
    )


def fetch_campus_projects(client: httpx.Client, now: datetime) -> Iterable[ProjectFeedResult]:
    """Read verified current-semester project cards via the public product sitemap.

    The Tilda backend API disallows robots. Use only its published site pages;
    rotate bounded batches and do not treat partial output as a deletion list.
    """
    if now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    source = "moscow_polytech_projects"
    label = "Московский Политех — витрина проектов"
    try:
        store = _project_store(_html(client, PROJECTS_URL), now)
        entries = _project_sitemap(client, store)
    except (httpx.HTTPError, _SourceError) as exc:
        detail = str(exc) if isinstance(exc, _SourceError) else type(exc).__name__
        yield ProjectFeedResult(source, label, [], error=detail)
        return

    local = now.astimezone(MSK)
    # Advances at a fixed hour on consecutive days, and on consecutive hours.
    count = (len(entries) + _PROJECT_BATCH - 1) // _PROJECT_BATCH
    offset = ((local.date().toordinal() + local.hour) % count) * _PROJECT_BATCH
    selected = list(entries.items())[offset:offset + _PROJECT_BATCH]
    projects = []
    failed = 0
    for product_id, url in selected:
        try:
            projects.append(_project_card(_html(client, url), product_id, url))
        except (httpx.HTTPError, _SourceError) as exc:
            failed += 1
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {401, 403, 429}:
                break
    partial = bool(failed) or len(entries) > len(selected)
    error = f"Не удалось проверить карточки проектов: {failed}" if failed else None
    yield ProjectFeedResult(source, label, projects, error=error, partial=partial)
