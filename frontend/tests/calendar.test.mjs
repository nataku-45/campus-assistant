import assert from 'node:assert/strict';
import { test } from 'node:test';
import { calendarEventsInScope, entriesForDay, findCalendarOverlaps, makeTimeline, minimumGridDayWidth, moscowMidnight, packTimeline } from '../src/lib/calendar.ts';

const iso = (clock) => `2026-11-19T${clock}:00+03:00`;
const lesson = { id: 'lesson', subject: 'Проектная деятельность', start_at: iso('17:50'), end_at: iso('19:20') };
function event(id, start_at, end_at, options = {}) {
  return { id, title: id, scope: options.scope ?? 'campus', status: options.status || 'published', occurrences: [{ id: `${id}-session`, start_at, end_at, all_day: options.allDay || false, time_unknown: options.unknown || false }] };
}

test('the combined calendar keeps campus and city events, including separate undated announcements', () => {
  const dated = [event('campus', iso('17:00'), null), event('city', iso('18:00'), null, { scope: 'city' })];
  const undated = [event('campus-unknown', null, null, { unknown: true }),
    event('city-unknown', null, null, { scope: 'city', unknown: true })];
  const day = moscowMidnight('2026-11-19');
  for (const [scope, expected] of [['all', ['campus', 'city']], ['campus', ['campus']], ['city', ['city']]]) {
    const timeline = makeTimeline([lesson], calendarEventsInScope(dated, scope));
    assert.equal(timeline.filter(({ kind }) => kind === 'class').length, 1);
    assert.deepEqual(entriesForDay(timeline, day).filter(({ kind }) => kind === 'event').map(({ item }) => item.id), expected);
    assert.deepEqual(calendarEventsInScope(undated, scope).map(({ id }) => id), expected.map((id) => `${id}-unknown`));
    assert.deepEqual(makeTimeline([], calendarEventsInScope(undated, scope)), []);
  }
});

test('reports exact intersection bounds rather than full lesson or event duration', () => {
  const timeline = makeTimeline([lesson], [event('event', iso('18:30'), iso('20:00'))]);
  assert.deepEqual(findCalendarOverlaps(timeline, true), [{ eventId: 'event', occurrenceId: 'event-session', classId: 'lesson',
    eventTitle: 'event', classTitle: lesson.subject, start: Date.parse(iso('18:30')), end: Date.parse(iso('19:20')), kind: 'interval' }]);
});

test('does not flag contact at the exclusive end, or unknown, cancelled, or all-day events', () => {
  const timeline = makeTimeline([lesson], [
    event('touch-start', iso('17:00'), iso('17:50')),
    event('touch-end', iso('19:20'), iso('21:00')),
    event('unknown-end-before', iso('17:00'), null),
    event('unknown-end-at-end', iso('19:20'), null),
    event('cancelled', iso('18:00'), iso('19:00'), { status: 'cancelled' }),
    event('unknown', iso('18:00'), iso('19:00'), { unknown: true }),
    event('all-day', iso('00:00'), null, { allDay: true }),
  ]);
  assert.deepEqual(findCalendarOverlaps(timeline, true), []);
});

test('a known start during class is a point, not a guessed duration', () => {
  const timeline = makeTimeline([lesson], [event('event', iso('18:30'), null)]);
  const [overlap] = findCalendarOverlaps(timeline, true);
  assert.equal(overlap.start, Date.parse(iso('18:30')));
  assert.equal(overlap.end, null);
  assert.equal(overlap.kind, 'start');
  assert.deepEqual(findCalendarOverlaps(timeline, false), []);
});

test('multi-day events occupy only the included Moscow days', () => {
  const timeline = makeTimeline([], [event('festival', iso('00:00'), '2026-11-21T00:00:00+03:00', { allDay: true })]);
  assert.equal(entriesForDay(timeline, moscowMidnight('2026-11-18')).length, 0);
  assert.equal(entriesForDay(timeline, moscowMidnight('2026-11-19')).length, 1);
  assert.equal(entriesForDay(timeline, moscowMidnight('2026-11-20')).length, 1);
  assert.equal(entriesForDay(timeline, moscowMidnight('2026-11-21')).length, 0);
});

test('simultaneous rendered cards get distinct columns, even when a point has a minimum display height', () => {
  const packed = packTimeline([
    { entry: 'class', top: 0, bottom: 80 }, { entry: 'event', top: 64, bottom: 106 },
    { entry: 'event-2', top: 77, bottom: 119 }, { entry: 'next', top: 119, bottom: 161 },
  ]);
  assert.deepEqual(packed.map(({ entry, column, columns }) => [entry, column, columns]),
    [['class', 0, 3], ['event', 1, 3], ['event-2', 2, 3], ['next', 0, 1]]);
});

test('a dense day keeps all 21 simultaneous cards in readable, distinct lanes', () => {
  const packed = packTimeline(Array.from({ length: 21 }, (_, entry) => ({ entry, top: 0, bottom: 42 })));
  assert.equal(packed.length, 21);
  assert.equal(new Set(packed.map(({ column }) => column)).size, 21);
  assert.equal(minimumGridDayWidth([]), 116);
  assert.ok(packed.every(({ columns }) => (minimumGridDayWidth(packed) - 1) / columns - 6 >= 90));
});
