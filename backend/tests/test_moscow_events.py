"""Deterministic HTTP adapter tests using the shapes observed on the public feeds."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

import httpx
import pytest

from app.integrations.moscow_events import fetch_moscow_events

NOW = datetime.fromisoformat("2026-11-18T18:01:00+03:00")
_CITY = "www.mos.ru"
_CALENDAR = "moscow.mchs.gov.ru"
_VAO = "www.sev-izm.ru"
_EMPTY_RSS = "<rss><channel/></rss>"


def _fetch(handler, now=NOW):
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        return {result.source: result for result in fetch_moscow_events(client, now)}


def _empty(request):
    if request.url.host == _CITY:
        return httpx.Response(200, json={"items": []})
    if request.url.host == _CALENDAR:
        return httpx.Response(200, json=[])
    assert request.url.host == _VAO
    return httpx.Response(200, text=_EMPTY_RSS)


def test_city_paginates_deduplicates_and_uses_occurrence_dates():
    # Metadata from the official listing, with an additional occurrence and
    # deliberate bad rows to exercise per-record handling.
    concert = {
        "id": 748928257, "title": "Мировые шедевры: перезагрузка", "status": "public_ebs",
        "date_from": "2026-10-01 13:00:00", "date_to": "2027-01-01 14:00:00",
        "occurrence_date_from": "2026-12-05 17:00:00", "occurrence_date_to": "2026-12-05 18:30:00",
        "spots": [{"title": "Мемориальный музей А.Н. Скрябина", "address": "Большой Николопесковский переулок, дом 11"}],
        "spheres": [{"title": "Концерты", "activated": 1}], "is_registration_active": 1,
        "text": "Не копировать редакционный текст",
    }
    other_show = {
        **concert, "occurrence_date_from": "2026-12-06T14:00:00Z",
        "occurrence_date_to": "invalid", "is_registration_active": 0,
    }
    calls = []

    def handler(request):
        if request.url.host != _CITY:
            return _empty(request)
        assert request.url.path == "/api/newsfeed/v4/frontend/json/ru/afisha"
        filters = json.loads(request.url.params["filter"])
        assert filters[">=occurrences.date_to"] == "2026-11-18 18:01:00"
        page = int(request.url.params["page"])
        calls.append((filters.get("spheres"), page))
        if "spheres" in filters:
            return httpx.Response(200, json={"items": [concert], "_meta": {"pageCount": 1}})
        items = [
            None, concert, {**concert, "id": 1, "status": "draft"},
            {**concert, "id": 2, "occurrence_date_from": "2026-11-18 17:55:00"},
            {**concert, "id": 3, "occurrence_date_from": "2026-12-05"},
            {**concert, "id": 4, "occurrence_date_from": None},
        ] if page == 1 else [other_show, concert]
        return httpx.Response(200, json={
            "items": items, "_meta": {"pageCount": 3},
            "_links": {"next": {"href": "https://example.test/not-followed"}},
        })

    result = _fetch(handler)["mos_ru"]
    assert result.error is None
    assert calls == [(None, 1), (None, 2), ([78299], 1)]
    first, second = result.events
    assert first.start_at.isoformat() == "2026-12-05T17:00:00+03:00"
    assert first.end_at.isoformat() == "2026-12-05T18:30:00+03:00"
    assert first.external_id != second.external_id
    assert second.start_at.isoformat() == "2026-12-06T17:00:00+03:00"
    assert second.end_at is None
    assert first.location == "Мемориальный музей А.Н. Скрябина, Большой Николопесковский переулок, дом 11"
    assert first.category == "Концерты"
    assert first.source_url == first.registration_url == "https://bilet.mos.ru/event/748928257/"
    assert second.registration_url is None
    assert first.description is None


def test_calendar_skips_observances_nonpublic_and_past_rows():
    public = {
        "id": 5000, "title": "День открытых дверей", "yearly": False,
        "start": "2026-11-28", "startTime": "1030", "end": "2026-11-28", "endTime": "1215",
        "allDay": False, "location": "Москва, учебный центр", "text": "<p>Вход свободный</p>",
    }
    rows = [
        # Calendar shape and annual observance observed on Nov 18, 2026.
        {"id": 596, "title": "День психолога МЧС России", "yearly": True, "allDay": True,
         "location": None, "start": "2026-11-22", "startTime": "0000", "end": "2026-11-22", "endTime": "2359"},
        {**public, "id": 12, "title": "Служебная тренировка", "text": ""},
        {**public, "id": 13, "start": "2026-11-18", "startTime": "1100"},
        {**public, "id": 14, "startTime": "2560"},
        {**public, "id": 15, "text": "Мероприятие отменено"},
        public,
        {**public, "id": 16, "allDay": True, "start": "2026-11-30", "end": "2026-12-01"},
    ]

    def handler(request):
        if request.url.host != _CALENDAR:
            return _empty(request)
        assert request.url.path.endswith("/kalendar-sobytiy/events")
        assert request.url.params["start"] == "2026-11-18"
        assert request.url.params["end"] == (NOW.date() + timedelta(days=60)).isoformat()
        return httpx.Response(200, json=rows)

    result = _fetch(handler)["moscow_mchs"]
    assert result.error is None
    timed, all_day = result.events
    assert timed.external_id == "5000"
    assert not timed.all_day
    assert timed.start_at.isoformat() == "2026-11-28T10:30:00+03:00"
    assert timed.end_at.isoformat() == "2026-11-28T12:15:00+03:00"
    assert timed.location == "Москва, учебный центр"
    assert timed.registration_url is None
    assert all_day.all_day
    assert all_day.start_at.isoformat() == "2026-11-30T00:00:00+03:00"
    assert all_day.end_at.isoformat() == "2026-12-02T00:00:00+03:00"


def _notice(id_, title, body, published, host="sev-izm.ru"):
    fields = {
        "title": title, "description": body, "pubDate": published,
        "link": f"https://{host}/mchs-po-vao-informiruet/{id_}/",
    }
    return "<item>" + "".join(f"<{key}>{escape(value)}</{key}>" for key, value in fields.items()) + "</item>"


def test_district_rss_extracts_real_announcement_not_publication_or_news():
    title = "Приглашаем всех на 34-й Открытый Чемпионат города Москвы по боевому развертыванию!"
    when = "Wed, 23 Sep 2026 11:55:00 +0300"
    notice = "Встречаемся 25 сентября 2026 года на территории стадиона «РЖД Арена» &#40;ул. Большая Черкизовская, д. 125&#41;. Начинаем в 11:00."
    data = "<rss><channel>" + "".join([
        _notice(4938, title, notice, when),
        _notice(4936, "Учения в Москве завершились", notice, when),
        _notice(4935, title, "Смотрите новость", when),
        _notice(4934, title, notice, when, host="example.test"),
        _notice(4933, title, notice + " Также в 14:00", when),
    ]) + "</channel></rss>"

    def handler(request):
        if request.url.host != _VAO:
            return _empty(request)
        assert request.url.path == "/mchs-po-vao-informiruet/rss/"
        return httpx.Response(200, text=data)

    result = _fetch(handler, datetime.fromisoformat("2026-09-24T12:00:00+03:00"))["moscow_mchs_vao"]
    assert result.error is None
    (event,) = result.events
    assert event.external_id == "4938"
    assert event.source_url == "https://www.sev-izm.ru/mchs-po-vao-informiruet/4938/"
    assert event.start_at.isoformat() == "2026-09-25T11:00:00+03:00"
    assert event.location == "стадиона «РЖД Арена» (ул. Большая Черкизовская, д. 125)"
    assert event.description is None
    assert _fetch(handler)["moscow_mchs_vao"].events == []


@pytest.mark.parametrize("broken_response, expected", [
    (httpx.Response(403), "HTTP 403"),
    (httpx.Response(200, json={"unexpected": []}), "items"),
])
def test_source_failure_is_lazy_and_isolated(broken_response, expected):
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        return broken_response if request.url.host == _CITY else _empty(request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = iter(fetch_moscow_events(client, NOW))
        assert not hosts
        first = next(results)
        assert first.source == "mos_ru" and first.events == [] and expected in first.error
        assert hosts == [_CITY]
        assert [(r.source, r.events, r.error) for r in results] == [
            ("moscow_mchs", [], None), ("moscow_mchs_vao", [], None),
        ]
    assert hosts == [_CITY, _CALENDAR, _VAO]
