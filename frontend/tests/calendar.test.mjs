import assert from 'node:assert/strict';
import { test } from 'node:test';
import { upcomingSessions } from '../src/lib/calendar.ts';
import { eventText } from '../src/lib/eventText.ts';
import { calendarEventsInScope, entriesForDay, findCalendarOverlaps, makeTimeline, minimumGridDayWidth, moscowMidnight, packTimeline } from '../src/lib/calendar.ts';

const iso = (clock) => `2026-11-19T${clock}:00+03:00`;
const lesson = { id: 'lesson', subject: 'Проектная деятельность', start_at: iso('17:50'), end_at: iso('19:20') };
test('upcoming list retains running events and the next repeat, excluding past and next week', () => {
  const repeat = event('repeat', iso('09:00'), null);
  repeat.occurrences.push(...event('later', iso('14:00'), null).occurrences);
  const data = [repeat, event('over', iso('10:00'), iso('12:00')),
    event('running', iso('11:00'), iso('13:00')), event('later-week', '2026-11-23T00:00:00+03:00', null)];
  const items = upcomingSessions(makeTimeline([], data), moscowMidnight('2026-11-16'), Date.parse(iso('12:00')));
  assert.deepEqual(items.map(i => i.occurrence.id), ['running-session', 'later-session']);
});

test('VK links show readable labels without altering regular brackets', () => {
  assert.equal(eventText('[club33|Клуб] со [https://vk.ru/sber|Сбером] [12+]'), 'Клуб со Сбером [12+]');
});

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
  assert.equal(minimumGridDayWidth([]), 96);
  assert.ok(packed.every(({ columns }) => (minimumGridDayWidth(packed) - 1) / columns - 6 >= 90));
});
