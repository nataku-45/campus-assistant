"""Проверка алгоритма пересечений: границы, полное накрытие, cannot_check."""
from __future__ import annotations

from datetime import date, timedelta
from functools import partial

import pytest

from app.services.conflict import compute_conflict, overlap_minutes
from app.timeutil import to_public, utcnow

from .conftest import at, make_classes, make_event, make_group as create_group

DAY = date(2026, 11, 16)
make_group = partial(create_group, coverage=(DAY, DAY + timedelta(days=1)))


def test_overlap_zero_when_touching():
    assert overlap_minutes(at(DAY, 9, 0), at(DAY, 10, 40), at(DAY, 10, 40), at(DAY, 12, 10)) == 0


def test_overlap_one_minute():
    assert overlap_minutes(at(DAY, 10, 39), at(DAY, 10, 41), at(DAY, 10, 40), at(DAY, 12, 10)) == 1


def test_overlap_full_cover():
    assert overlap_minutes(at(DAY, 9, 0), at(DAY, 14, 0), at(DAY, 10, 40), at(DAY, 12, 10)) == 90


def test_overlap_disjoint_intervals():
    assert overlap_minutes(at(DAY, 8, 0), at(DAY, 9, 0), at(DAY, 10, 40), at(DAY, 12, 10)) == 0


def test_conflict_when_event_inside_lesson(db):
    group = make_group(db)
    make_classes(db, group, [("Линейная алгебра", DAY, 10, 40, 12, 10)])
    event = make_event(db, start=at(DAY, 10, 0), end=at(DAY, 11, 0))

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert len(result.overlaps) == 1
    assert result.overlaps[0].overlap_minutes == 20
    assert result.overlaps[0].subject == "Линейная алгебра"


def test_tight_gap_right_after_class_is_conflict(db):
    group = make_group(db)
    make_classes(db, group, [("Английский язык", DAY, 10, 40, 12, 10)])
    event = make_event(db, start=at(DAY, 12, 10), end=at(DAY, 13, 0))

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert "Не успеваете из-за пары" in result.message
    [overlap] = result.overlaps
    assert overlap.kind == "tight"
    assert overlap.gap_minutes == 0


def test_twenty_minute_buffer_is_not_enough(db):
    group = make_group(db)
    make_classes(db, group, [("История", DAY, 16, 10, 18, 10)])
    event = make_event(db, start=at(DAY, 18, 25), end=at(DAY, 19, 0))

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert result.overlaps[0].gap_minutes == 15


def test_gap_above_buffer_is_no_conflict(db):
    group = make_group(db)
    make_classes(db, group, [("История", DAY, 16, 10, 18, 10)])
    event = make_event(db, start=at(DAY, 18, 35), end=at(DAY, 19, 0))

    result = compute_conflict(db, group.id, event)

    assert result.state == "no_conflict"


def test_two_lessons_reported_separately(db):
    group = make_group(db)
    make_classes(
        db,
        group,
        [("Математика", DAY, 9, 0, 10, 30), ("Физика", DAY, 10, 40, 12, 10)],
    )
    event = make_event(db, start=at(DAY, 9, 30), end=at(DAY, 11, 0))

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert {item.subject for item in result.overlaps} == {"Математика", "Физика"}
    assert [item.overlap_minutes for item in result.overlaps] == [60, 20]


def test_cannot_check_without_group(db):
    event = make_event(db, start=at(DAY, 10, 0), end=at(DAY, 11, 0))
    result = compute_conflict(db, None, event)
    assert result.state == "cannot_check"
    assert "группа не выбрана" in result.message.lower()


def test_cannot_check_when_time_unknown(db):
    group = make_group(db)
    make_classes(db, group, [("История", DAY, 10, 40, 12, 10)])
    event = make_event(db, time_unknown=True)

    result = compute_conflict(db, group.id, event)

    assert result.state == "cannot_check"


def test_cannot_check_when_schedule_missing(db):
    group = make_group(db, code="261-999", synced=False)
    event = make_event(db, start=at(DAY, 10, 0), end=at(DAY, 11, 0))

    result = compute_conflict(db, group.id, event)

    assert result.state == "cannot_check"
    assert "не загружено" in result.message


def test_cannot_check_when_schedule_stale(db):
    group = make_group(db)
    group.synced_at = utcnow() - timedelta(days=30)
    db.commit()
    event = make_event(db, start=at(DAY, 10, 0), end=at(DAY, 11, 0))

    result = compute_conflict(db, group.id, event)

    assert result.state == "cannot_check"
    assert "устарело" in result.message


def test_multi_day_event_checks_each_occurrence(db):
    from app.models import EventOccurrence

    group = make_group(db)
    make_classes(db, group, [("Химия", DAY + timedelta(days=1), 10, 40, 12, 10)])
    event = make_event(db, start=at(DAY, 10, 0), end=at(DAY, 11, 0))
    db.add(
        EventOccurrence(
            event_id=event.id,
            start_at=at(DAY + timedelta(days=1), 10, 0),
            end_at=at(DAY + timedelta(days=1), 11, 0),
        )
    )
    db.commit()
    db.refresh(event)

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert to_public(result.overlaps[0].start_at).date() == DAY + timedelta(days=1)


@pytest.mark.parametrize("minutes", [1, 30, 90])
def test_expected_minutes(db, minutes: int):
    group = make_group(db, code=f"261-{minutes:03d}")
    make_classes(db, group, [("Пара", DAY, 10, 0, 12, 0)])
    event = make_event(db, start=at(DAY, 10, 0), end=at(DAY, 10, 0) + timedelta(minutes=minutes))

    result = compute_conflict(db, group.id, event)

    assert result.overlaps[0].overlap_minutes == minutes


def test_open_ended_is_cannot_check_even_when_lessons_end_before_start(db):
    group = make_group(db)
    make_classes(
        db,
        group,
        [("Линейная алгебра", DAY, 9, 0, 10, 30), ("Английский язык", DAY, 10, 40, 12, 10)],
    )
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    result = compute_conflict(db, group.id, event)

    # Оценка даёт «пересечений нет», но это не полный no_conflict.
    assert result.state == "cannot_check"
    assert result.estimated_end is True
    assert result.overlaps == []
    assert "по оценке" in result.message.lower().lower()


def test_open_ended_lesson_ending_at_start_is_tight_conflict(db):
    group = make_group(db)
    make_classes(db, group, [("История", DAY, 16, 10, 18, 30)])
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert "Не успеваете из-за пары" in result.message
    assert result.overlaps[0].kind == "tight"


def test_open_ended_lesson_crossing_start_is_ongoing_conflict(db):
    group = make_group(db)
    make_classes(db, group, [("Английский язык", DAY, 18, 20, 19, 50)])
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert "ещё идёт до 19:50" in result.message
    assert result.overlaps[0].kind == "ongoing"


def test_open_ended_later_lesson_is_estimated_conflict(db):
    group = make_group(db)
    make_classes(db, group, [("Физика", DAY, 19, 30, 21, 0)])
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert result.estimated_end is True
    [overlap] = result.overlaps
    assert overlap.subject == "Физика"
    assert overlap.overlap_minutes == 60
    assert "по оценке" in result.message.lower()


def test_open_ended_does_not_use_next_day_lessons_in_diagnostics(db):
    group = make_group(db)
    make_classes(db, group, [("Химия", DAY + timedelta(days=1), 9, 0, 10, 30)])
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    result = compute_conflict(db, group.id, event)

    assert result.state == "cannot_check"
    assert "Химия" not in result.message


def test_known_conflict_wins_over_open_ended_part(db):
    from app.models import EventOccurrence

    group = make_group(db)
    make_classes(db, group, [("Математика", DAY, 10, 40, 12, 10)])
    event = make_event(db, start=at(DAY, 11, 0), end=at(DAY, 12, 0))
    db.add(EventOccurrence(event_id=event.id, start_at=at(DAY, 18, 30), end_at=None))
    db.commit()
    db.refresh(event)

    result = compute_conflict(db, group.id, event)

    assert result.state == "conflict"
    assert result.overlaps[0].subject == "Математика"


def test_estimated_without_overlap_stays_cannot_check(db):
    group = make_group(db)
    make_classes(db, group, [("Линейная алгебра", DAY, 9, 0, 10, 30)])
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    result = compute_conflict(db, group.id, event)

    assert result.state == "cannot_check"
    assert result.estimated_end is True
    assert result.assumed_duration_minutes == 120
    assert "по оценке" in result.message.lower()


def test_estimate_duration_override_changes_verdict(db):
    group = make_group(db)
    make_classes(db, group, [("Физика", DAY, 20, 0, 21, 0)])
    event = make_event(db, start=at(DAY, 18, 30), end=None)

    short = compute_conflict(db, group.id, event, assume_duration_minutes=90)
    long = compute_conflict(db, group.id, event, assume_duration_minutes=120)

    assert short.state == "cannot_check"
    assert short.estimated_end is True
    assert long.state == "conflict"
    assert long.estimated_end is True
    assert long.overlaps[0].overlap_minutes == 30


def test_all_day_is_not_estimated(db):
    group = make_group(db)
    make_classes(db, group, [("История", DAY, 10, 40, 12, 10)])
    event = make_event(db, start=at(DAY, 0), end=None)
    event.occurrences[0].all_day = True
    db.commit()

    result = compute_conflict(db, group.id, event)

    assert result.state == "cannot_check"
    assert result.estimated_end is False


def test_invalid_end_is_not_estimated(db):
    group = make_group(db)
    make_classes(db, group, [("История", DAY, 10, 40, 12, 10)])
    event = make_event(db, start=at(DAY, 18, 30), end=at(DAY, 18, 0))

    result = compute_conflict(db, group.id, event)

    assert result.state == "cannot_check"
    assert result.estimated_end is False
    assert "некорректн" in result.message.lower()