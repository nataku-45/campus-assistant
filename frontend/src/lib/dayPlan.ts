import type { ClassSession, Event } from "../api/types";
import type { Recommendation } from "../api/planner";

export type DayEvent = Pick<Recommendation, "event" | "occurrence" | "estimated_end" | "assumed_duration_minutes" | "reason">;

export interface PlanItem {
  id: string;
  title: string;
  start: number;
  end: number;
  place: string | null;
  event?: DayEvent;
}

export function lessonItem(lesson: ClassSession): PlanItem {
  return { id: lesson.id, title: lesson.subject, place: lesson.room,
    start: Date.parse(lesson.start_at), end: Date.parse(lesson.end_at) };
}

export function eventItem(event: DayEvent): PlanItem {
  const session = event.occurrence;
  const start = Date.parse(session.start_at ?? "");
  const end = event.estimated_end ? start + (event.assumed_duration_minutes ?? 0) * 60000
    : Date.parse(session.end_at ?? "");
  return { id: session.id, title: event.event.title, place: event.event.location, start, end, event };
}

export function checkSlot(candidate: PlanItem, items: PlanItem[]) {
  if (!Number.isFinite(candidate.start) || !Number.isFinite(candidate.end) || candidate.end <= candidate.start)
    return "Не удалось проверить длительность.";
  const conflict = items.find(row => candidate.start < row.end && row.start < candidate.end);
  return conflict ? "Пересечение с «" + conflict.title + "»" : "";
}

// The recommendation feed drops started sessions and only returns the top 20.
// Reconcile previously chosen sessions against the current public calendar.
export function savedSessions(events: Event[], ids: Set<string>, date: string): DayEvent[] {
  const start = Date.parse(date + "T00:00:00+03:00");
  return events.flatMap(event => event.status !== "published" ? [] : event.occurrences
    .filter(session => {
      const time = Date.parse(session.start_at ?? "");
      return ids.has(session.id) && !session.time_unknown && !session.all_day &&
        time >= start && time < start + 86400000;
    }).map(occurrence => ({event, occurrence, estimated_end: !occurrence.end_at, reason:""})));
}

export function buildDay(lessons: ClassSession[], options: DayEvent[], selected: string[], restored: DayEvent[] = []) {
  const rows = lessons.map(lessonItem);
  const choices = options.map(eventItem);
  const saved = restored.map(eventItem);
  const missing: string[] = [];
  for (const id of new Set(selected)) {
    const item = choices.find(option => option.id === id) ?? saved.find(option => option.id === id);
    if (!item || checkSlot(item, rows)) missing.push(id);
    else rows.push(item);
  }
  rows.sort((a,b) => a.start - b.start);
  const available = choices.filter(item => !selected.includes(item.id)).sort((a,b) => a.start - b.start);
  return { rows, available, missing };
}

export function readSelection(key: string): string[] {
  try {
    const ids: unknown = JSON.parse(localStorage.getItem(key) ?? "[]");
    return Array.isArray(ids) ? [...new Set(ids.filter((id): id is string => typeof id === "string"))] : [];
  } catch { return []; }
}
