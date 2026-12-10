from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs

import httpx
import pytest

from app.integrations import campus_events as campus

NOW = datetime(2026, 11, 18, 15, tzinfo=timezone.utc)
EVENTS_PATH = "/events/"
OPEN_PATH = "/postupayushchim/dni-otkrytykh-dverey/"
PROJECT_PATH = "/cpd_mospolytech"
SITEMAP_PATH = "/sitemap-store.xml"


def listing(*slugs: str) -> str:
    links = "".join(f'<a class="card-news-wide__link" href="/events/{slug}/">Подробнее</a>' for slug in slugs)
    return f'<div id="ajax-pager">{links}<a href="/events/index.php?PAGEN_1=2">Следующая</a></div>'


def article(lead: str, title: str = "Лекция", *, date: str = "10 ноября 2026") -> str:
    return (
        f'<div class="news-detail-head__date">{date}</div>'
        f'<h1 class="news-detail-head__title">{title}</h1>'
        f'<div class="news-detail-body__wrap">{lead}<p><a href="/apply/">Зарегистрироваться</a></p></div>'
    )


def open_card(element_id: str, num: str, rest: str = "ноября 2026 в 18:30") -> str:
    return (
        f'<div class="card-date is-red" id="bx_{element_id}">'
        f'<div class="numerical-item"><div>{num}</div><div>{rest}</div></div>'
        '<div class="card-date__text">Место проведения: онлайн</div>'
        f'<a href="{OPEN_PATH}registration/?id={element_id}"><span>Зарегистрироваться</span></a></div>'
    )


def open_days(*cards: str) -> str:
    return '<main><h1>Дни открытых дверей</h1>' + "".join(cards) + '</main>'


def run_events(responses, **kwargs):
    def handle(request):
        result = responses.get(request.url.path, "")
        if isinstance(result, httpx.Response):
            return result
        return httpx.Response(200, text=result)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        return {result.source: result for result in campus.fetch_campus_events(client, NOW, **kwargs)}


def test_official_events_use_evidenced_schedule_and_run_without_vk():
    results = run_events({
        EVENTS_PATH: listing("conference", "festival", "timed", "expired", "application", "post", "no-year"),
        OPEN_PATH: open_days(open_card("43", "26")),
        "/events/conference/": article(
            '7 и 8 декабря 2026 года в отделе музея «Квартира Г. М. Кржижановского» '
            '(г. Москва, ул. Садовническая, 30, стр.1) пройдет студенческая конференция.',
            "Конференция",
        ),
        "/events/festival/": article("20 и 21 ноября в Сколково пройдет фестиваль «Нейрофест-2026».", "Фестиваль"),
        "/events/timed/": article("19 ноября 2026 года в 9:30 состоится лекция."),
        "/events/expired/": article("7 ноября 2026 года в 12:00 состоится лекция."),
        "/events/application/": article("1 декабря 2026 года состоится прием заявок на конкурс."),
        "/events/post/": article("До 6 декабря 2026 года идёт регистрация.", date="20 ноября 2026"),
        "/events/no-year/": article("22 ноября состоится очередная ежегодная лекция."),
    })
    assert set(results) >= {"moscow_polytech_events", "moscow_polytech_open_days", "telegram_profkommospolytech"}
    feed = results["moscow_polytech_events"]
    assert feed.error is None
    assert [event.external_id for event in feed.events] == ["conference", "festival", "timed"]
    conference, festival, timed = feed.events
    assert conference.start_at.isoformat() == "2026-12-07T00:00:00+03:00"
    assert conference.end_at.isoformat() == "2026-12-09T00:00:00+03:00"
    assert "Москва" in conference.location
    assert conference.registration_url == f"{campus.POLYTECH}/apply/"
    assert festival.all_day and festival.start_at.day == 20
    assert not timed.all_day and timed.start_at.isoformat() == "2026-11-19T09:30:00+03:00"


@pytest.mark.parametrize("text", [
    "22 ноября 2026 года в Москве не состоится лекция.",
    "22 и 25 ноября 2026 года состоится лекция.",
    "31 ноября 2026 года состоится лекция.",
    "22 ноября 2026 года в 25:00 состоится лекция.",
    "С 22 ноября 2026 года состоится лекция.",
])
def test_untrustworthy_schedules_are_not_published(text):
    result = run_events({EVENTS_PATH: listing("lecture"), "/events/lecture/": article(text),
                         OPEN_PATH: open_days(open_card("12", "26"))})
    assert result["moscow_polytech_events"].events == []


def test_open_days_parse_separate_cards_and_survive_event_site_failure():
    results = run_events({EVENTS_PATH: httpx.Response(503), OPEN_PATH: open_days(
        open_card("old", "18", "ноября 2026 в 17:30"),
        open_card("18031", "26"),
        open_card("18032", "05", "декабря 2026 в 11:00"),
        open_card("no-year", "28", "ноября в 18:30"),
    )})
    assert results["moscow_polytech_events"].error
    feed = results["moscow_polytech_open_days"]
    assert feed.error is None
    assert [event.external_id for event in feed.events] == ["18031", "18032"]
    event = feed.events[0]
    assert event.start_at.isoformat() == "2026-11-26T18:30:00+03:00"
    assert event.location == "онлайн"
    assert event.source_url.endswith("/#bx_18031")
    assert event.registration_url.endswith("/registration/?id=18031")


def test_official_event_detail_failure_keeps_other_results():
    feed = run_events({EVENTS_PATH: listing("confirmed", "offline"),
                       "/events/confirmed/": article("22 ноября 2026 года состоится лекция."),
                       "/events/offline/": httpx.Response(503),
                       OPEN_PATH: open_days(open_card("12", "26"))})["moscow_polytech_events"]
    assert len(feed.events) == 1
    assert feed.error


def test_vk_accepts_verified_event_groups_and_scheduled_wall_posts_without_token_in_url():
    moment = NOW + timedelta(days=2)
    routes = []
    checked_domains = set()

    def handle(request):
        routes.append(request.url.path)
        if request.url.path == EVENTS_PATH:
            return httpx.Response(200, text=listing())
        if request.url.path == OPEN_PATH:
            return httpx.Response(200, text=open_days(open_card("12", "26")))
        if request.url.host == "t.me":
            return httpx.Response(200, text="")
        params = parse_qs(request.content.decode())
        assert request.url.host == "api.vk.com" and not request.url.query and request.method == "POST"
        assert params["access_token"] == ["private-token"]
        if request.url.path == "/method/wall.get":
            [domain] = params["domain"]
            checked_domains.add(domain)
            if domain == "volunteer_mp":
                return httpx.Response(200, json={"response": {"items": [{"text": "https://vk.ru/event123"}]}})
            if domain != "moscowpolytech":
                return httpx.Response(200, json={"response": {"items": []}})
            return httpx.Response(200, json={"response": {"items": [
                {"date": int(moment.timestamp()), "text": "Пост с датой публикации, не мероприятие."},
                {"text": "https://vk.com/event123 https://vk.ru/event124 https://vk.com/event125"},
                {"id": 32, "owner_id": -33991085, "date": int(NOW.timestamp()),
                 "text": "Вечер настольных игр\n📅 23 ноября, 18:00–20:00\n📍 А-100\nРегистрация: https://example.org/form"},
             ]}})
        assert request.url.path == "/method/groups.getById"
        assert params["group_ids"] in (["123,124,125"], ["123"])
        valid = {"type": "event", "is_closed": 0, "name": "Фестиваль",
                 "start_date": int(moment.timestamp()), "place": {"address": "Москва"}}
        return httpx.Response(200, json={"response": {"groups": [
            {**valid, "id": 123}, {**valid, "id": 124, "is_closed": 1},
            {**valid, "id": 125, "start_date": None}, {**valid, "id": 999},
        ]}})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        feeds = {feed.source: feed for feed in campus.fetch_campus_events(client, NOW, vk_token="private-token")}
    assert routes.count("/method/groups.getById") == 2
    assert {"fitmospolytech", "volunteer_mp", "yachtclubmp", "playpolytech", "profkommospolytech"} <= checked_domains
    event, announcement = feeds["vk_moscow_polytech"].events
    assert event.start_at == moment and event.source_url == "https://vk.com/event123"
    assert event.location == "Москва"
    assert announcement.source_url == "https://vk.com/wall-33991085_32"
    assert announcement.start_at.isoformat() == "2026-11-23T18:00:00+03:00"
    assert announcement.end_at.isoformat() == "2026-11-23T20:00:00+03:00"
    assert announcement.registration_url == "https://example.org/form"
    [volunteer] = feeds["vk_campus_volunteer"].events
    assert volunteer.category == "Волонтёрство"


def test_vk_api_failure_does_not_echo_token_or_block_public_sources():
    result = run_events({EVENTS_PATH: listing(), OPEN_PATH: open_days(open_card("12", "26")),
                         "/method/wall.get": httpx.Response(200, json={"error": {"error_msg": "secret"}})},
                        vk_token="secret")
    assert result["moscow_polytech_open_days"].events
    assert "secret" not in result["vk_moscow_polytech"].error


def test_public_union_feed_reads_event_date_and_skips_deadline_and_cross_channel_markup():
    def message(key, body):
        return (f'<div class="tgme_widget_message" data-post="{key}">'
                f'<div class="tgme_widget_message_text">{body}</div>'
                '<time datetime="2026-11-18T10:00:00+00:00"></time></div>')

    url = "/s/profkommospolytech"
    results = run_events({EVENTS_PATH: listing(), OPEN_PATH: open_days(open_card("12", "26")), url: (
        message("profkommospolytech/30", "🎄 Зимний уикенд<br>Ждём тебя 23 декабря (ср) в 16:30 — в Добро.Центре."
                '<br>Регистрация на мероприятие <a href="https://example.org/form">по ссылке</a>')
        + message("profkommospolytech/31", "Набор заявок<br>Регистрация до 23 ноября в 23:59.")
        + message("another_channel/32", "Фестиваль<br>📅 24 ноября, 17:00")
        + message("profkommospolytech/33", "Набор заявок<br>🗓 Итоги премии объявим 25 января 2027 года.")
    )})
    [event] = results["telegram_profkommospolytech"].events
    assert event.source_url == "https://t.me/profkommospolytech/30"
    assert event.title == "Зимний уикенд"
    assert event.start_at.isoformat() == "2026-12-23T16:30:00+03:00"
    assert event.location == "Добро.Центре"
    assert event.registration_url == "https://example.org/form"


def project_home(semester="осенний семестр 2026–2027 учебного года"):
    return f'''<title>2025-2026</title><div class="t119__preface t-descr">Проекты университета<br>
    в рамках дисциплины «Проектная деятельность»<br>на {semester}</div>
    <div id="rec123"><script>t_store_init('123',options);</script></div>'''


def product_path(uid, store="123"):
    return f"/tproduct/{store}-{uid}-student-project"


def sitemap(*uids):
    urls = [f"http://projects.mospolytech.ru{product_path(uid)}" for uid in uids]
    urls += [f"https://example.com{product_path(99)}", f"https://projects.mospolytech.ru{product_path(98, '999')}"]
    return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + ''.join(f'<url><loc>{url}</loc></url>' for url in urls) + '</urlset>')


def product(uid):
    return f'''<div class="t-store__product-snippet" data-product-uid="{uid}">
      <h1 class="js-store-prod-name">Проект &amp; лаборатория {uid}</h1>
      <div class="js-store-prod-text">Описание <strong>проекта</strong></div>
      <span class="t-store__prod-popup__brand">IT</span><a href="/application/">Записаться</a></div>'''


def run_projects(routes, now=NOW):
    def handle(request):
        assert request.url.host == "projects.mospolytech.ru"
        result = routes[request.url.path]
        return result if isinstance(result, httpx.Response) else httpx.Response(200, text=result)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        [feed] = campus.fetch_campus_projects(client, now)
        return feed


def test_projects_require_current_showcase_and_real_product_card():
    feed = run_projects({PROJECT_PATH: project_home(), SITEMAP_PATH: sitemap(11), product_path(11): product(11)})
    assert feed.source == "moscow_polytech_projects"
    assert not feed.partial and feed.error is None
    [item] = feed.projects
    assert item.title == "Проект & лаборатория 11" and item.external_id == "11"
    assert item.category == "IT" and item.description == "Описание проекта"
    assert item.application_url == "https://projects.mospolytech.ru/application/"
    assert item.source_url == "https://projects.mospolytech.ru" + product_path(11)
    assert not hasattr(item, "start_at")


def test_projects_rotate_bounded_batches_and_keep_verified_results(monkeypatch):
    monkeypatch.setattr(campus, "_PROJECT_BATCH", 2)
    routes = {PROJECT_PATH: project_home(), SITEMAP_PATH: sitemap(11, 12, 13, 14),
              product_path(11): product(11), product_path(12): product(12),
              product_path(13): product(13), product_path(14): product(99)}
    feeds = [run_projects(routes, NOW + timedelta(days=extra)) for extra in (0, 1)]
    assert all(f.partial for f in feeds)
    assert {p.external_id for feed in feeds for p in feed.projects} == {"11", "12", "13"}
    assert [f.error is not None for f in feeds].count(True) == 1


def test_stale_or_inaccessible_project_showcase_is_not_a_successful_empty_catalog():
    for page in (project_home("осенний семестр 2025–2026 учебного года"), httpx.Response(403), "unrelated"):
        result = run_projects({PROJECT_PATH: page})
        assert result.error and not result.projects
