import type { ClassSession, Event, EventScope, Occurrence } from "../api/types";

const MINUTE = 60_000;
const DAY = 24 * 60 * MINUTE;

export type CalendarEventScope = "all" | EventScope;

export function calendarEventsInScope(events: Event[], scope: CalendarEventScope): Event[] {
  return scope === "all" ? events : events.filter((event) => event.scope === scope);
}

export type TimelineEntry = {
  key: string;
  start: number;
  end: number | null;
} & ({ kind: "class"; item: ClassSession } | { kind: "event"; item: Event; occurrence: Occurrence });

export interface CalendarOverlap {
  eventId: string;
  occurrenceId: string;
  classId: string;
  eventTitle: string;
  classTitle: string;
  start: number;
  end: number | null;
  kind: "interval" | "start";
}

export function timestamp(iso: string | null): number | null {
  if (!iso) return null;
  const value = Date.parse(iso);
  return Number.isFinite(value) ? value : null;
}

export function moscowMidnight(key: string): number {
  return Date.parse(`${key}T00:00:00+03:00`);
}

export function makeTimeline(classes: ClassSession[], events: Event[]): TimelineEntry[] {
  const entries: TimelineEntry[] = [];
  for (const item of classes) {
    const start = timestamp(item.start_at);
    const end = timestamp(item.end_at);
    if (start === null || end === null || end <= start) continue;
    entries.push({ key: `class-${item.id}`, kind: "class", item, start, end });
  }
  for (const item of events) {
    item.occurrences.forEach((occurrence, index) => {
      const start = timestamp(occurrence.start_at);
      if (start === null || occurrence.time_unknown) return;
      const end = timestamp(occurrence.end_at);
      entries.push({ key: `event-${item.id}-${index}`, kind: "event", item, occurrence, start,
        end: end !== null && end > start ? end : null });
    });
  }
  return entries.sort((a, b) => a.start - b.start || (a.kind === b.kind ? a.key.localeCompare(b.key) : a.kind === "class" ? -1 : 1));
}

/** Timeline is sorted by start. Show one current or upcoming session per event. */
export function upcomingSessions(timeline: TimelineEntry[], weekStart: number, now: number) {
  const seen = new Set<string>();
  const result: Extract<TimelineEntry, {kind: "event"}>[] = [];
  for (const entry of timeline) {
    if (entry.kind !== "event" || entry.item.status !== "published" || seen.has(entry.item.id)) continue;
    if (entry.start >= weekStart + 7 * DAY) break;
    const cutoff = Math.max(weekStart, now);
    if (entry.end === null ? entry.start < cutoff : entry.end <= cutoff) continue;
    seen.add(entry.item.id);
    result.push(entry);
    if (result.length === 4) break;
  }
  return result;
}

export function entriesForDay(entries: TimelineEntry[], dayStart: number): TimelineEntry[] {
  return entries.filter(({ start, end }) => start < dayStart + DAY && (end === null ? start >= dayStart : end > dayStart));
}

export function findCalendarOverlaps(timeline: TimelineEntry[], hasConfirmedSchedule: boolean): CalendarOverlap[] {
  if (!hasConfirmedSchedule) return [];
  const classes = timeline.filter((entry) => entry.kind === "class");
  const pairs: CalendarOverlap[] = [];
  for (const entry of timeline) {
    if (entry.kind !== "event" || entry.occurrence.all_day || entry.item.status !== "published") continue;
    for (const lesson of classes) {
      if (lesson.kind !== "class" || lesson.end === null) continue;
      const start = Math.max(entry.start, lesson.start);
      const end = entry.end === null ? null : Math.min(entry.end, lesson.end);
      if (end === null ? entry.start < lesson.start || entry.start >= lesson.end : end <= start) continue;
      pairs.push({ eventId: entry.item.id, occurrenceId: entry.occurrence.id, classId: lesson.item.id, eventTitle: entry.item.title,
        classTitle: lesson.item.subject, start, end, kind: end === null ? "start" : "interval" });
    }
  }
  return pairs.sort((a, b) => a.start - b.start);
}

export interface GridSegment<T> {
  entry: T;
  top: number;
  bottom: number;
}

export type Packed<T> = GridSegment<T> & { column: number; columns: number };

export function minimumGridDayWidth<T>(segments: Packed<T>[]): number {
  // The day includes a 1px border and each card uses 6px for its lane gap.
  return segments.reduce((width, { columns }) => Math.max(width, columns * 96 + 1), 96);
}

/** Partition by rendered height; cards cannot cover one another, even for short or point events. */
export function packTimeline<T>(segments: GridSegment<T>[]): Packed<T>[] {
  const placed: Packed<T>[] = [];
  let cluster: Packed<T>[] = [];
  let clusterEnd = -Infinity;
  let ends: number[] = [];
  const flush = () => {
    for (const block of cluster) placed.push({ ...block, columns: ends.length });
    cluster = [];
    ends = [];
    clusterEnd = -Infinity;
  };
  const sorted = [...segments].sort((a, b) => a.top - b.top || a.bottom - b.bottom);
  for (const segment of sorted) {
    if (segment.top >= clusterEnd) flush();
    let column = ends.findIndex((end) => end <= segment.top);
    if (column < 0) column = ends.length;
    ends[column] = segment.bottom;
    cluster.push({ ...segment, column, columns: 0 });
    clusterEnd = Math.max(clusterEnd, segment.bottom);
  }
  flush();
  return placed;
}

export function minuteFromDay(timestampMs: number, dayStart: number): number {
  return (timestampMs - dayStart) / MINUTE;
}
