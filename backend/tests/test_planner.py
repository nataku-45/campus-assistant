"""Planner: только конкретные проверенные сеансы, устойчивость к отказу источников."""
from __future__ import annotations

import json
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.api import public
from app.config import settings
from app.integrations import mospolytech, planner_llm, timetable
from app.models import CITY_FEED_KIND, ClassSession, EventOccurrence, Organization
from app.ratelimit import BUCKETS
from app.services import planner

from .conftest import at, make_classes, make_event, make_group

PATH = "/api/planner/recommendations"
MONDAY = date(2026, 11, 16)
TUESDAY = MONDAY + timedelta(days=1)
WEDNESDAY = MONDAY + timedelta(days=2)
FRIDAY = MONDAY + timedelta(days=4)
NOW = at(MONDAY, 8)


@pytest.fixture(autouse=True)
def stable_clock(monkeypatch):
    monkeypatch.setattr(planner, "utcnow", lambda: NOW)
    monkeypatch.setattr(settings, "planner_llm_api_key", "")
    BUCKETS.pop("planner:testclient", None)
    yield
    BUCKETS.pop("planner:testclient", None)


@pytest.fixture
def group(db, monkeypatch, tmp_path):
    monkeypatch.setattr(timetable, "FIXTURES_DIR", tmp_path)
    (tmp_path / "test.csv").write_text(
        "group;subject;date;start;end\n"
        f"261-338;Математика;{MONDAY};09:00;10:30\n"
        f"261-338;Физика;{MONDAY};12:20;13:50\n"
        f"261-338;Практика;{FRIDAY};09:00;10:30\n", encoding="utf-8",
    )
    group = make_group(db)
    group.synced_at = NOW - timedelta(hours=1)
    db.commit()
    make_classes(db, group, [
        ("Математика", MONDAY, 9, 0, 10, 30),
        ("Физика", MONDAY, 12, 20, 13, 50),
        ("Практика", FRIDAY, 9, 0, 10, 30),
    ])
    return group


def post(client, group, first=MONDAY, last=MONDAY, **options):
    body = {"group_id": group.id, "from": first.isoformat(), "to": last.isoformat(), **options}
    response = client.post(PATH, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_conflicts_half_open_and_unknown_times(client, db, group):
    window = make_event(db, title="Окно", start=at(MONDAY, 10, 30), end=at(MONDAY, 12, 20))
    after = make_event(db, title="После пар", start=at(MONDAY, 13, 50), end=at(MONDAY, 14, 30))
    free = make_event(db, title="Свободный день", start=at(TUESDAY, 13), end=at(TUESDAY, 14))
    before = make_event(db, title="До пар", start=at(MONDAY, 8, 30), end=at(MONDAY, 9))
    make_event(db, title="Накладка", start=at(MONDAY, 10, 30) - timedelta(seconds=1), end=at(MONDAY, 11))
    no_end = make_event(db, title="Нет окончания", start=at(MONDAY, 14))
    make_event(db, title="Нет времени", start=at(MONDAY, 0), end=at(MONDAY, 23, 59), time_unknown=True)
    make_event(db, title="Прошедшее", start=at(MONDAY, 7), end=at(MONDAY, 8))
    make_event(db, title="Учебный пример", start=at(MONDAY, 14), end=at(MONDAY, 15), is_demo=True)
    for status in ("cancelled", "postponed", "draft", "archived"):
        make_event(db, title=status, start=at(MONDAY, 14), end=at(MONDAY, 15), status=status)

    plan = post(client, group, last=TUESDAY)
    assert plan["schedule_state"] == "ready"
    assert plan["from"] == MONDAY.isoformat() and plan["to"] == TUESDAY.isoformat()
    assert plan["ai_state"] == "not_requested"
    assert plan["excluded"] == {"conflict": 1, "unverified": 1}
    assert [(item["event"]["id"], item["timing"]) for item in plan["recommendations"]] == [
        (window.id, "window"), (after.id, "after_classes"), (no_end.id, "after_classes"),
        (free.id, "free_day"), (before.id, "before_classes"),
    ]
    assert plan["estimated"] == 1
    assert next(item for item in plan["recommendations"] if item["event"]["id"] == no_end.id)["estimated_end"] is True
    assert plan["recommendations"][0]["occurrence"]["start_at"] == "2026-11-16T10:30:00+03:00"


def test_one_day_plan_matches_schedule_and_calendar_across_midnight(client, db, group, monkeypatch):
    monkeypatch.setattr(public, "utcnow", lambda: NOW)
    last_slot = make_event(db, start=at(MONDAY, 23), end=at(TUESDAY, 0))
    overnight = make_event(db, start=at(MONDAY, 23, 30))
    conflict = make_event(db, start=at(MONDAY, 9), end=at(MONDAY, 10))
    make_event(db, start=at(TUESDAY, 0), end=at(TUESDAY, 1))
    day = {"from": MONDAY.isoformat(), "to": MONDAY.isoformat()}
    schedule = client.get(f"/api/groups/{group.id}/schedule", params=day).json()
    calendar = client.get("/api/events", params=day).json()
    plan = post(client, group, scope="all")
    assert schedule["state"] == plan["schedule_state"] == "ready"
    assert [row["start_at"] for row in schedule["classes"]] == [
        "2026-11-16T09:00:00+03:00", "2026-11-16T12:20:00+03:00",
    ]
    assert {event["id"] for event in calendar} == {last_slot.id, overnight.id, conflict.id}
    assert plan["excluded"] == {"conflict": 1, "unverified": 1}
    assert [item["event"]["id"] for item in plan["recommendations"]] == [last_slot.id]


def test_day_plan_uses_configured_duration_only_for_estimates(client, db, group, monkeypatch):
    monkeypatch.setattr(settings, "event_default_duration_minutes", 75)
    estimated = make_event(db, start=at(MONDAY, 15))
    exact = make_event(db, start=at(MONDAY, 17), end=at(MONDAY, 18))
    items = {item["event"]["id"]: item for item in post(client, group)["recommendations"]}
    assert items[estimated.id]["estimated_end"] is True
    assert items[estimated.id]["assumed_duration_minutes"] == 75
    assert items[estimated.id]["occurrence"]["end_at"] is None
    assert items[exact.id]["estimated_end"] is False
    assert items[exact.id]["assumed_duration_minutes"] is None


@pytest.mark.parametrize("gap", [0, 15, 19, 20])
def test_short_transfer_warning_keeps_window_and_after_classes(client, db, group, gap):
    for stop in (at(MONDAY, 10, 30), at(MONDAY, 13, 50)):
        start = stop + timedelta(minutes=gap)
        make_event(db, start=start, end=start + timedelta(minutes=45))

    plan = post(client, group)
    assert plan["excluded"]["conflict"] == 0
    assert sorted(item["timing"] for item in plan["recommendations"]) == ["after_classes", "window"]
    for item in plan["recommendations"]:
        if gap < 20:
            assert f"На переход после пары — {gap} мин." in item["reason"]
            assert "Можно не успеть" in item["reason"]
        else:
            assert "На переход" not in item["reason"]


def test_only_one_verified_occurrence_survives(client, db, group):
    multi = make_event(db, start=at(MONDAY, 9, 30), end=at(MONDAY, 10))
    db.add_all([
        EventOccurrence(event_id=multi.id, start_at=at(MONDAY, 13, 50), end_at=at(MONDAY, 14, 10)),
        EventOccurrence(event_id=multi.id, start_at=at(TUESDAY, 9), end_at=at(TUESDAY, 10)),
        EventOccurrence(event_id=multi.id, start_at=at(MONDAY, 22), end_at=at(WEDNESDAY, 1)),
    ])
    db.commit()

    plan = post(client, group, last=TUESDAY)
    assert plan["excluded"] == {"conflict": 1, "unverified": 1}
    [item] = plan["recommendations"]
    assert item["event"]["id"] == multi.id
    assert item["event"]["occurrences"] == [item["occurrence"]]
    assert item["occurrence"]["start_at"].startswith("2026-11-16T13:50")


def test_preferences_scope_and_missing_ai_key(client, db, group, monkeypatch):
    campus = make_event(db, title="Квиз", start=at(MONDAY, 11), end=at(MONDAY, 12))
    city = make_event(db, title="Роботы", start=at(TUESDAY, 16), end=at(TUESDAY, 17))
    city.source.kind = CITY_FEED_KIND
    city.organization = Organization(name="Робоклуб", category="Наука")
    db.commit()
    monkeypatch.setattr(planner_llm.httpx, "post", lambda *a, **kw: pytest.fail("No AI HTTP without key/opt-in"))

    baseline = post(client, group, last=TUESDAY)
    assert baseline["recommendations"][0]["event"]["id"] == campus.id
    params = dict(categories=["НАУКА"], timing="free_day", query="Хочу робот")
    preferences = post(client, group, last=TUESDAY, **params)
    assert [item["event"]["id"] for item in preferences["recommendations"]] == [city.id]
    assert "по вашей теме" in preferences["recommendations"][0]["reason"]
    without_key = post(client, group, last=TUESDAY, use_ai=True, **params)
    assert without_key["ai_state"] == "fallback"
    assert without_key["recommendations"] == preferences["recommendations"]
    assert [item["event"]["id"] for item in post(client, group, last=TUESDAY, scope="city")["recommendations"]] == [city.id]
    assert [item["event"]["id"] for item in post(client, group, last=TUESDAY, scope="campus")["recommendations"]] == [campus.id]


def test_plain_query_uses_word_forms_not_addresses_and_does_not_pad(client, db, group):
    direct = make_event(db, title="Письма с войны", start=at(MONDAY, 15), end=at(MONDAY, 16))
    descriptive = make_event(db, title="Архивная лекция", start=at(MONDAY, 16), end=at(MONDAY, 17))
    descriptive.description = "Исследователи расскажут о Второй мировой войне."
    unrelated = make_event(db, title="Час рисунка", start=at(MONDAY, 14), end=at(MONDAY, 15))
    unrelated.location = "Музей войны"
    make_event(db, title="Война: лекция во время пары", start=at(MONDAY, 13), end=at(MONDAY, 14))
    db.commit()
    result = post(client, group, query="война")
    assert [item["event"]["id"] for item in result["recommendations"]] == [direct.id, descriptive.id]
    assert result["excluded"]["conflict"] == 1
    empty = post(client, group, query="астрономия")
    assert empty["recommendations"] == [] and "нет подтверждённых совпадений" in empty["message"]
    assert post(client, group, query="")["recommendations"][0]["event"]["id"] == unrelated.id


@pytest.mark.parametrize("reply,expected_state", [
    ([{"number": 2, "evidence": "Блокадный Ленинград"}], "used"),
    ([], "used"),
    ([{"number": 2, "evidence": "битва, которой нет в источнике"}], "fallback"),
    ([{"number": 3, "evidence": "Альфа"}], "fallback"),
    ([{"number": True, "evidence": "Альфа"}], "fallback"),
    ("http_error", "fallback"), ("non_json", "fallback"),
])
def test_ai_filters_verified_options_by_meaning(client, db, group, monkeypatch, reply, expected_state):
    make_event(db, title="Альфа", start=at(MONDAY, 14), end=at(MONDAY, 14, 30))
    b = make_event(db, title="Блокадный Ленинград", start=at(MONDAY, 14), end=at(MONDAY, 14, 30))
    make_event(db, title="Война: конфликт", start=at(MONDAY, 13), end=at(MONDAY, 13, 30))
    calls = []

    def provider(url, **kwargs):
        calls.append(kwargs)
        request = httpx.Request("POST", url)
        if reply == "http_error":
            return httpx.Response(503, request=request)
        content = "уточните запрос" if reply == "non_json" else json.dumps({"matches": reply})
        return httpx.Response(200, request=request, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(settings, "llm_api_key", "unit-test-only")
    monkeypatch.setattr(planner_llm.httpx, "post", provider)
    baseline = post(client, group, query="война", use_ai=False)
    assert not calls
    assert baseline["recommendations"] == []
    plan = post(client, group, query="война", use_ai=True)
    assert len(calls) == 1 and calls[0]["timeout"] <= 7
    sent = json.loads(calls[0]["json"]["messages"][1]["content"])
    assert set(sent) == {"query", "limit", "events"}
    assert [item["title"] for item in sent["events"]] == ["Альфа", "Блокадный Ленинград"]
    assert all(set(item) == {"number", "title", "description"} for item in sent["events"])
    assert plan["excluded"]["conflict"] == 1
    assert plan["ai_state"] == expected_state
    if reply == [{"number": 2, "evidence": "Блокадный Ленинград"}]:
        assert [item["event"]["id"] for item in plan["recommendations"]] == [b.id]
        assert "«Блокадный Ленинград»" in plan["recommendations"][0]["reason"]
    else:
        assert plan["recommendations"] == baseline["recommendations"]


def test_ai_can_find_relevant_event_beyond_first_eight(client, db, group, monkeypatch):
    for i in range(12):
        make_event(db, title=f"Альфа {i:02}", start=at(MONDAY, 14), end=at(MONDAY, 14, 30))
    semantic = make_event(db, title="Январь 1944 года", start=at(MONDAY, 17), end=at(MONDAY, 18))
    semantic.summary = "Снятие блокады Ленинграда"
    db.commit()

    def select_semantic(query, events, limit):
        indexed = next(item for item in events if item["title"] == semantic.title)
        assert indexed["number"] > 8 and "блокады" in indexed["description"]
        return [(indexed["number"], "Снятие блокады Ленинграда")]

    monkeypatch.setattr(planner_llm, "match_interests", select_semantic)
    result = post(client, group, query="война", use_ai=True)
    assert [item["event"]["id"] for item in result["recommendations"]] == [semantic.id]


def test_unavailable_stale_and_outside_coverage_are_not_free_days(client, db, group, monkeypatch):
    make_event(db, start=at(MONDAY, 14), end=at(MONDAY, 15))
    monkeypatch.setattr(planner_llm, "match_interests", lambda *args: pytest.fail("No AI on unverified schedule"))
    outside = post(client, group, last=FRIDAY + timedelta(days=2))
    assert outside["schedule_state"] == "outside_coverage" and outside["recommendations"] == []
    group.synced_at = NOW - timedelta(days=21)
    db.commit()
    stale = post(client, group, query="Квиз", use_ai=True)
    assert stale["schedule_state"] == "stale" and stale["excluded"]["unverified"] == 1
    group.synced_at = None
    db.commit()
    unavailable = post(client, group)
    assert unavailable["schedule_state"] == "unavailable" and unavailable["recommendations"] == []


def test_fresh_cached_dmami_rows_cannot_confirm_gap_between_imports(client, db, group, monkeypatch):
    group.schedule_source = "https://rasp.dmami.ru (261-338)"
    db.commit()
    make_event(db, start=at(WEDNESDAY, 14), end=at(WEDNESDAY, 15))
    monkeypatch.setattr(settings, "schedule_provider", "dmami")
    monkeypatch.setattr(settings, "schedule_auto_sync", True)

    def unavailable(*args, **kwargs):
        raise mospolytech.MospolytechError("offline")

    monkeypatch.setattr(mospolytech, "fetch_schedule", unavailable)
    plan = post(client, group, first=WEDNESDAY, last=WEDNESDAY)
    assert plan["schedule_state"] == "unavailable"
    assert plan["excluded"] == {"conflict": 0, "unverified": 1} and plan["recommendations"] == []


def test_live_official_schedule_validates_classes_and_empty_days_without_db_write(client, db, group, monkeypatch):
    # Локальная свежая выгрузка покрывает даты, но её данные не перебивают источник:
    # её пара заканчивается в 10:30, официальная в этом тесте — в 12:10.
    synced = group.synced_at
    db.commit()
    blocked = make_event(db, title="На паре", start=at(MONDAY, 11), end=at(MONDAY, 12))
    allowed = make_event(db, title="День без пар по источнику", start=at(TUESDAY, 9), end=at(TUESDAY, 10))
    counts = db.scalar(select(func.count()).select_from(ClassSession))
    monkeypatch.setattr(settings, "schedule_provider", "dmami")
    monkeypatch.setattr(settings, "schedule_auto_sync", True)
    payload = {
        "status": "ok", "group": {"dateFrom": "2026-11-16", "dateTo": "2026-11-22"},
        "grid": {"1": {"2": [{"sbj": "Пара", "df": "2026-11-16", "dt": "2026-11-16"}]}},
    }

    def fetch(code, *, timeout):
        assert code == group.code and timeout <= 5
        return payload

    monkeypatch.setattr(mospolytech, "fetch_schedule", fetch)
    plan = post(client, group, last=TUESDAY)
    assert plan["schedule_state"] == "ready"
    assert plan["schedule_synced_at"] == "2026-11-16T08:00:00+03:00"
    assert plan["excluded"]["conflict"] == 1
    [item] = plan["recommendations"]
    assert item["event"]["id"] == allowed.id and item["timing"] == "free_day"
    assert item["event"]["id"] != blocked.id
    assert post(client, group, first=TUESDAY, last=TUESDAY)["schedule_state"] == "ready"
    assert post(client, group, last=FRIDAY + timedelta(days=3))["schedule_state"] == "outside_coverage"
    db.refresh(group)
    assert group.synced_at == synced and db.scalar(select(func.count()).select_from(ClassSession)) == counts

    payload["grid"] = "bad payload"
    fallback = post(client, group)
    assert fallback["schedule_source"] == "fixtures/test.csv" and fallback["schedule_state"] == "ready"
    group.synced_at = None
    db.commit()
    payload["grid"] = {}
    assert post(client, group)["schedule_state"] == "unavailable"


def test_official_numeric_even_week_never_loses_classes():
    even_monday = MONDAY + timedelta(days=7)
    payload = {
        "status": "ok", "group": {"dateFrom": str(MONDAY), "dateTo": str(even_monday)},
        "grid": {"1": {"1": [{"sbj": "Чётная неделя", "df": str(MONDAY), "dt": str(even_monday), "week": "2"}]}},
    }
    [lesson] = mospolytech.parse_schedule(payload, MONDAY, even_monday)
    assert lesson["start_at"] == at(even_monday, 9)


def test_request_validation_and_group_not_found(client, group):
    body = {"group_id": group.id, "from": "2026-11-16", "to": "2026-11-16"}
    assert client.post(PATH, json={**body, "group_id": "missing"}).status_code == 404
    for invalid in ({"from": "2026-11-16T00:00"}, {"to": "2027-01-01"}, {"from": "2026-11-17"},
                    {"scope": "foo"}, {"limit": 21}, {"use_ai": "true"}, {"query": "x" * 241}):
        assert client.post(PATH, json={**body, **invalid}).status_code == 422


def test_planner_only_deepseek_config(monkeypatch):
    monkeypatch.setattr(settings, "planner_llm_api_key", "planner-test-only")
    monkeypatch.setattr(settings, "llm_api_key", "shared-test-only")

    def provider(url, **kwargs):
        assert url == "https://api.deepseek.com/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer planner-test-only"
        assert kwargs["json"]["model"] == "deepseek-flash"
        assert kwargs["json"]["thinking"] == {"type": "disabled"}
        request = httpx.Request("POST", url)
        return httpx.Response(200, request=request, json={"choices": [{"message": {"content": '{"matches":[{"number":1,"evidence":"тема"}]}'}}]})

    monkeypatch.setattr(planner_llm.httpx, "post", provider)
    assert planner_llm.match_interests("тестовый запрос", [{"number": 1, "title": "тема"}], 6) == [(1, "тема")]

def test_estimated_conflict_is_excluded_as_conflict(client, db, group):
    make_event(db, title="Без окончания внутри пары", start=at(MONDAY, 12, 30))

    plan = post(client, group)

    assert plan["excluded"] == {"conflict": 1, "unverified": 0}
    assert plan["recommendations"] == []
    assert plan["estimated"] == 0
