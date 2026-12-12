"""Публичное и редакторское API: доступ, импорт, дедупликация, справки."""
from __future__ import annotations

from datetime import date, timedelta

from app.models import CITY_FEED_KIND, EventOccurrence, Organization
from app.timeutil import iso

from .conftest import at, make_classes, make_event, make_group

DAY = date(2026, 11, 16)


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_events_empty(client):
    response = client.get("/api/events", params={"from": "2026-11-16", "to": "2026-11-22"})
    assert response.status_code == 200
    assert response.json() == []


def test_catalog_search_filters_and_paginates_both_scopes(client, db):
    campus = make_event(db, title="Лекция о космосе", start=at(DAY, 11), end=at(DAY, 12))
    city = make_event(db, title="Планетарий", start=at(DAY, 10), end=at(DAY, 11))
    city.source.kind = CITY_FEED_KIND
    city.description = "Наблюдения за звёздами и лекция о космосе."
    city.organization = Organization(name="Афиша Москвы", category="Наука")
    make_event(db, title="Лекция о космосе (дата уточняется)", time_unknown=True)
    db.commit()
    params = {"from": str(DAY), "to": str(DAY), "q": "КОСМОСЕ", "include_undated": True, "limit": 1}
    first = client.get("/api/events/page", params=params).json()
    second = client.get("/api/events/page", params={**params, "offset": 1}).json()
    filtered = client.get("/api/events/page", params={**params, "scope": "city", "category": "Наука"}).json()
    assert first["total"] == second["total"] == 3
    assert [item["id"] for item in first["items"]] == [city.id]
    assert [item["id"] for item in second["items"]] == [campus.id]
    assert filtered["total"] == 1 and filtered["categories"] == ["Наука"]


def test_event_visible_and_detail(client, db):
    event = make_event(db, title="Открытая лекция", start=at(DAY, 12, 0), end=at(DAY, 13, 0))

    listing = client.get("/api/events", params={"from": "2026-11-16", "to": "2026-11-22"})
    assert [item["id"] for item in listing.json()] == [event.id]

    detail = client.get(f"/api/events/{event.id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["title"] == "Открытая лекция"
    assert body["occurrences"][0]["start_at"] == iso(at(DAY, 12, 0))
    assert body["certificate"]["status"] == "unknown"


def test_time_unknown_events_are_separate(client, db):
    make_event(db, title="Без времени", time_unknown=True)

    week = client.get("/api/events", params={"from": "2026-11-16", "to": "2026-11-22"}).json()
    unknown = client.get("/api/events", params={"time_unknown": "true"}).json()

    assert week == []
    assert [item["title"] for item in unknown] == ["Без времени"]


def test_draft_event_is_not_public(client, db):
    event = make_event(db, title="Черновик", start=at(DAY, 12, 0), end=at(DAY, 13, 0), status="draft")
    assert client.get(f"/api/events/{event.id}").status_code == 404


def test_conflicts_endpoint(client, db):
    group = make_group(db, coverage=(DAY, DAY))
    make_classes(db, group, [("Информатика", DAY, 10, 40, 12, 10)])
    event = make_event(db, start=at(DAY, 10, 0), end=at(DAY, 11, 0))

    response = client.get("/api/conflicts", params={"eventId": event.id, "groupId": group.id})
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "conflict"
    assert body["overlaps"][0]["overlap_minutes"] == 20


def test_conflict_without_group_is_cannot_check(client, db):
    event = make_event(db, start=at(DAY, 10, 0), end=at(DAY, 11, 0))
    body = client.get("/api/conflicts", params={"eventId": event.id}).json()
    assert body["state"] == "cannot_check"


def test_calendar_card_and_planner_agree_on_days_without_coverage(client, db):
    group = make_group(db, coverage=(DAY, DAY))
    # A legacy class from another snapshot cannot extend confirmed coverage.
    next_day = DAY + timedelta(days=1)
    make_classes(db, group, [("Старая пара", next_day, 10, 0, 12, 0)])
    event = make_event(db, start=at(next_day, 10), end=at(next_day, 11))
    params = {"from": str(next_day), "to": str(next_day)}
    calendar = client.get(f"/api/groups/{group.id}/schedule", params=params).json()
    card = client.get("/api/conflicts", params={"eventId": event.id, "groupId": group.id}).json()
    planner = client.post("/api/planner/recommendations", json={**params, "group_id": group.id}).json()
    assert calendar["state"] == card["schedule_state"] == planner["schedule_state"] == "outside_coverage"
    assert calendar["classes"] == [] and card["state"] == "cannot_check" and planner["recommendations"] == []

    covered = make_event(db, start=at(DAY, 10), end=at(DAY, 11))
    free = client.get("/api/conflicts", params={"eventId": covered.id, "groupId": group.id}).json()
    assert free["state"] == "no_conflict"


def test_card_conflict_and_ics_use_the_selected_session(client, db):
    group = make_group(db, coverage=(DAY, DAY))
    make_classes(db, group, [("Практика", DAY, 10, 0, 11, 0)])
    event = make_event(db, start=at(DAY, 10), end=at(DAY, 11))
    second = EventOccurrence(event_id=event.id, start_at=at(DAY, 12), end_at=at(DAY, 13))
    db.add(second)
    db.commit()
    common = {"eventId": event.id, "groupId": group.id}
    assert client.get("/api/conflicts", params=common).json()["state"] == "conflict"
    assert client.get("/api/conflicts", params={**common, "occurrence_id": second.id}).json()["state"] == "no_conflict"
    response = client.get(f"/api/events/{event.id}/calendar.ics", params={"occurrence_id": second.id})
    assert f"UID:{second.id}@campus-assistant" in response.text
    assert "DTSTART:20261116T090000Z" in response.text
    assert client.get("/api/conflicts", params={**common, "occurrence_id": "missing"}).status_code == 404


def test_ics_requires_known_time(client, db):
    event = make_event(db, title="Без времени", time_unknown=True)
    assert client.get(f"/api/events/{event.id}/calendar.ics").status_code == 422


def test_ics_file_for_known_time(client, db):
    event = make_event(db, start=at(DAY, 12, 0), end=at(DAY, 13, 0))
    response = client.get(f"/api/events/{event.id}/calendar.ics")
    assert response.status_code == 200
    assert response.text.startswith("BEGIN:VCALENDAR")
    assert "DTSTART:20261116T090000Z" in response.text


def test_admin_requires_session(client):
    assert client.get("/api/admin/me").status_code == 401
    assert client.patch("/api/admin/events/evt_x", json={"title": "взлом"}).status_code == 401
    assert client.post("/api/admin/imports/text", json={"text": "текст публикации"}).status_code == 401


def test_login_rejects_wrong_password(client):
    response = client.post("/api/admin/login", json={"login": "editor", "password": "wrong-password"})
    assert response.status_code == 401


def test_login_and_me(client):
    response = client.post(
        "/api/admin/login", json={"login": "editor", "password": "campus-editor-2026"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"
    assert client.get("/api/admin/me").json()["login"] == "editor"


def test_import_creates_draft_and_deduplicates(client, editor):
    text = "Лекция о космосе\n20 ноября, 18:00–19:30, ауд. В-101.\nВход свободный."

    first = client.post("/api/admin/imports/text", json={"text": text})
    assert first.status_code == 200
    draft = first.json()
    assert draft["status"] == "needs_review"
    assert "ai_unavailable" in draft["confidence_flags"]
    assert draft["source_text"].startswith("Лекция о космосе")

    second = client.post("/api/admin/imports/text", json={"text": text})
    assert second.status_code == 200
    assert second.json()["id"] == draft["id"]
    assert second.json()["deduplicated"] is True


def test_approve_requires_critical_fields(client, editor):
    draft = client.post(
        "/api/admin/imports/text", json={"text": "Мероприятие без времени и места, но с текстом."}
    ).json()

    response = client.post(f"/api/admin/drafts/{draft['id']}/approve")
    assert response.status_code == 422
    errors = response.json()["detail"]["errors"]
    assert any("название" in error.lower() for error in errors)


def test_full_editorial_flow(client, editor):
    draft = client.post(
        "/api/admin/imports/text",
        json={"text": "Хакатон по веб-разработке\n21 ноября, 12:20–13:50, ауд. А-100."},
    ).json()

    patched = client.patch(
        f"/api/admin/drafts/{draft['id']}",
        json={
            "fields": {
                "title": "Хакатон по веб-разработке",
                "start_at": "2026-11-21T12:20:00+03:00",
                "end_at": "2026-11-21T13:50:00+03:00",
                "location": "А-100",
                "summary": "Хакатон для студентов.",
            }
        },
    )
    assert patched.status_code == 200
    assert patched.json()["manually_edited"] is True

    approved = client.post(f"/api/admin/drafts/{draft['id']}/approve")
    assert approved.status_code == 200, approved.text
    event = approved.json()
    assert event["status"] == "published"
    assert event["occurrences"][0]["start_at"] == "2026-11-21T12:20:00+03:00"

    # Черновик после публикации повторно не публикуется.
    assert client.post(f"/api/admin/drafts/{draft['id']}/approve").status_code == 409

    # Публичная карточка доступна без входа.
    assert client.get(f"/api/events/{event['id']}").status_code == 200


def test_certificate_requires_evidence(client, editor, db):
    event = make_event(db, start=at(DAY, 12, 0), end=at(DAY, 13, 0))

    without = client.put(f"/api/admin/events/{event.id}/certificate", json={"status": "confirmed_yes"})
    assert without.status_code == 422

    with_note = client.put(
        f"/api/admin/events/{event.id}/certificate",
        json={"status": "confirmed_yes", "note": "Подтверждено письмом организатора", "issuer": "Клуб"},
    )
    assert with_note.status_code == 200
    certificate = with_note.json()["certificate"]
    assert certificate["status"] == "confirmed_yes"
    assert certificate["verified_at"] is not None


def test_audit_log_records_actions(client, editor, db):
    event = make_event(db, start=at(DAY, 12, 0), end=at(DAY, 13, 0))
    client.put(
        f"/api/admin/events/{event.id}/certificate",
        json={"status": "confirmed_no", "note": "Организатор подтвердил отсутствие справки"},
    )

    log = client.get("/api/admin/audit-log").json()
    actions = {entry["action"] for entry in log}
    assert "auth.login" in actions
    assert "certificate.update" in actions


def test_event_patch_moves_date_and_requires_recheck(client, editor, db):
    event = make_event(db, start=at(DAY, 12, 0), end=at(DAY, 13, 0))
    client.put(
        f"/api/admin/events/{event.id}/certificate",
        json={"status": "confirmed_yes", "note": "Подтверждено организатором"},
    )

    response = client.patch(
        f"/api/admin/events/{event.id}",
        json={"start_at": "2026-11-18T12:00:00+03:00", "end_at": "2026-11-18T13:00:00+03:00"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["occurrences"][0]["start_at"].startswith("2026-11-18T12:00")
    assert body["certificate"]["status"] == "unknown"
    assert "повторной проверки" in (body["certificate"]["note"] or "")


def test_admin_schedule_sync_from_fixture(client, editor):
    response = client.post(
        "/api/admin/schedules/sync",
        json={"group_code": "261-338", "provider": "fixture", "source_file": "schedule_261-338.csv"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["synced"][0]["created"] == 6

    schedule = client.get(
        "/api/groups/group_261_338/schedule", params={"from": "2026-11-16", "to": "2026-11-22"}
    ).json()
    assert len(schedule["classes"]) == 6


def test_schedule_sync_requires_admin(client, db):
    make_group(db, code="261-338")
    response = client.post("/api/admin/schedules/sync", json={"group_code": "261-338"})
    # без входа доступ закрыт
    assert response.status_code == 401

def test_conflicts_endpoint_exposes_estimated_end(client, db):
    group = make_group(db, coverage=(DAY, DAY))
    make_classes(db, group, [("Физика", DAY, 20, 0, 21, 0)])
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    body = client.get("/api/conflicts", params={"eventId": event.id, "groupId": group.id}).json()

    assert body["state"] == "conflict"
    assert body["estimated_end"] is True
    assert body["assumed_duration_minutes"] == 120
    assert body["overlaps"][0]["kind"] == "overlap"
    assert body["overlaps"][0]["overlap_minutes"] == 30


def test_conflicts_endpoint_exposes_tight_kind_and_gap(client, db):
    group = make_group(db, coverage=(DAY, DAY))
    make_classes(db, group, [("История", DAY, 16, 10, 18, 10)])
    event = make_event(db, start=at(DAY, 18, 25), end=at(DAY, 19, 0))

    body = client.get("/api/conflicts", params={"eventId": event.id, "groupId": group.id}).json()

    assert body["overlaps"][0]["kind"] == "tight"
    assert body["overlaps"][0]["gap_minutes"] == 15