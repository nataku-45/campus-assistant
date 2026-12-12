"""Регрессии, найденные на реальных данных VK и расписания."""
from __future__ import annotations

from datetime import date, timedelta

from app.models import Organization
from app.services.conflict import compute_conflict

from .conftest import at, make_classes, make_event, make_group

DAY = date(2026, 11, 19)


def test_event_without_end_stays_in_its_own_week(client, db):
    event = make_event(db, title="Малый кубок КВН", start=at(DAY, 18, 30), end=None)

    week = client.get("/api/events", params={"from": "2026-11-16", "to": "2026-11-22"}).json()
    later = client.get("/api/events", params={"from": "2026-12-01", "to": "2026-12-07"}).json()

    assert [item["id"] for item in week] == [event.id]
    assert later == []


def test_event_without_end_uses_estimated_duration(db):
    group = make_group(db, coverage=(DAY, DAY + timedelta(days=1)))
    make_classes(db, group, [("Английский язык", DAY, 18, 20, 19, 50)])
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert result.estimated_end is True
    assert result.overlaps[0].kind == "ongoing"
    assert "ещё идёт" in result.message


def test_admin_events_search_works(client, editor, db):
    make_event(db, title="Малый кубок КВН Московского Политеха", start=at(DAY, 18, 30), end=None)
    make_event(db, title="Турнир по шахматам", start=at(DAY, 10, 0), end=at(DAY, 11, 0))

    response = client.get("/api/admin/events", params={"q": "КВН"})

    assert response.status_code == 200, response.text
    assert [item["title"] for item in response.json()] == ["Малый кубок КВН Московского Политеха"]


def test_admin_events_search_is_case_insensitive(client, editor, db):
    make_event(db, title="Малый кубок КВН Московского Политеха", start=at(DAY, 18, 30), end=None)

    response = client.get("/api/admin/events", params={"q": "квн"})

    assert response.status_code == 200, response.text
    assert [item["title"] for item in response.json()] == ["Малый кубок КВН Московского Политеха"]


def test_stub_organizations_hidden_from_catalog(client, db):
    db.add(Organization(name="Московский Политех"))
    db.commit()

    names = [item["name"] for item in client.get("/api/organizations").json()]

    assert "Московский Политех" not in names


def test_multi_week_event_visible_in_each_covered_week(client, db):
    event = make_event(db, title="Длинный фестиваль", start=at(date(2026, 12, 2), 10, 0), end=at(date(2026, 12, 2), 12, 0))
    # Второе проведение на следующей неделе.
    from app.models import EventOccurrence

    db.add(
        EventOccurrence(
            event_id=event.id,
            start_at=at(date(2026, 12, 9), 10, 0),
            end_at=at(date(2026, 12, 9), 12, 0),
        )
    )
    db.commit()

    first = client.get("/api/events", params={"from": "2026-11-30", "to": "2026-12-06"}).json()
    second = client.get("/api/events", params={"from": "2026-12-07", "to": "2026-12-13"}).json()

    assert [item["id"] for item in first] == [event.id]
    assert [item["id"] for item in second] == [event.id]


def test_indefinite_event_not_in_next_month(client, db):
    start = at(date(2026, 11, 30), 23, 0)
    event = make_event(db, title="Ночное событие", start=start, end=start + timedelta(hours=1))

    november = client.get("/api/events", params={"from": "2026-11-30", "to": "2026-12-06"}).json()

    assert [item["id"] for item in november] == [event.id]
