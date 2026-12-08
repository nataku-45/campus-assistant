"""Regression coverage for the calendar's unscoped weekly and undated API calls."""
from datetime import date

from app.models import CITY_FEED_KIND

from .conftest import at, make_event


WEEK = {"from": "2026-11-16", "to": "2026-11-22"}


def test_calendar_week_includes_city_and_campus_at_moscow_boundaries(client, db):
    first = date(2026, 11, 16)
    previous = date(2026, 11, 15)
    sunday = date(2026, 11, 22)
    following = date(2026, 11, 23)
    campus = make_event(db, start=at(first, 0))
    cross_midnight = make_event(db, start=at(previous, 23), end=at(first, 1))
    city = make_event(db, start=at(sunday, 23, 59))
    city.source.kind = CITY_FEED_KIND
    db.commit()
    make_event(db, start=at(previous, 23), end=at(first, 0))
    make_event(db, start=at(following, 0))
    make_event(db, start=at(first, 12), status="draft")
    make_event(db, start=at(first, 12), status="archived")
    make_event(db, start=at(first, 12), time_unknown=True)

    response = client.get("/api/events", params=WEEK)
    assert response.status_code == 200
    expected = {campus.id: "campus", cross_midnight.id: "campus", city.id: "city"}
    assert {row["id"]: row["scope"] for row in response.json()} == expected
    for scope in ("campus", "city"):
        filtered = client.get("/api/events", params={**WEEK, "scope": scope})
        assert filtered.status_code == 200
        assert {row["id"] for row in filtered.json()} == {key for key, value in expected.items() if value == scope}


def test_undated_calendar_keeps_both_sources_outside_week_grid(client, db):
    campus = make_event(db, time_unknown=True)
    city = make_event(db, time_unknown=True)
    city.source.kind = CITY_FEED_KIND
    db.commit()
    make_event(db, start=at(date(2026, 11, 18), 12))

    response = client.get("/api/events", params={**WEEK, "time_unknown": "true"})
    assert response.status_code == 200
    assert {row["id"]: row["scope"] for row in response.json()} == {campus.id: "campus", city.id: "city"}
