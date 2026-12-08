import type { Event, Occurrence } from "../api/types";
import { dayFromIso, formatDateRange, formatDateTime, formatLongDate, minutesOfDay, sameDay } from "./date";

export function primaryOccurrence(event: Event): Occurrence | null {
  return event.occurrences[0] ?? null;
}

export function isTimeUnknown(event: Event): boolean {
  const occurrence = primaryOccurrence(event);
  return !occurrence || occurrence.time_unknown || !occurrence.start_at;
}

/** Понятная подпись времени: дата, интервал или «Время уточняется». */
export function eventWhenLabel(event: Event): string {
  return occurrenceWhenLabel(primaryOccurrence(event));
}

export function occurrenceWhenLabel(occurrence: Occurrence | null): string {
  if (!occurrence || occurrence.time_unknown || !occurrence.start_at) {
    return "Время уточняется";
  }
  if (occurrence.all_day) {
    const start = dayFromIso(occurrence.start_at);
    const endTime = occurrence.end_at ? Date.parse(occurrence.end_at) : NaN;
    const end = Number.isFinite(endTime) ? dayFromIso(new Date(endTime - 1).toISOString()) : null;
    if (start && end && !sameDay(start, end)) {
      return `${formatLongDate(start)} — ${formatLongDate(end)} · время не указано`;
    }
    if (start) return `${formatLongDate(start)} · время не указано`;
  }
  const start = dayFromIso(occurrence.start_at);
  const end = occurrence.end_at ? dayFromIso(occurrence.end_at) : null;
  if (start && end && !sameDay(start, end)) {
    return `${formatDateTime(occurrence.start_at)} — ${formatDateTime(occurrence.end_at)}`;
  }
  return formatDateRange(occurrence.start_at, occurrence.end_at);
}

export function eventLink(id: string, occurrenceId?: string): string {
  return `/events/${encodeURIComponent(id)}${occurrenceId ? `?session=${encodeURIComponent(occurrenceId)}` : ""}`;
}

export function eventIcsLink(id: string, occurrence: Occurrence): string {
  return `/api/events/${encodeURIComponent(id)}/calendar.ics?occurrence_id=${encodeURIComponent(occurrence.id)}`;
}

/** Ключ сортировки: известное время — по началу, неизвестное — в конце. */
export function eventSortKey(event: Event): number {
  const occurrence = primaryOccurrence(event);
  if (!occurrence || occurrence.time_unknown || !occurrence.start_at) {
    return Number.MAX_SAFE_INTEGER;
  }
  const time = new Date(occurrence.start_at).getTime();
  return Number.isNaN(time) ? Number.MAX_SAFE_INTEGER : time;
}

export function eventStartMinutes(event: Event): number | null {
  const occurrence = primaryOccurrence(event);
  if (!occurrence || occurrence.time_unknown) return null;
  return minutesOfDay(occurrence.start_at);
}

export function eventEndMinutes(event: Event): number | null {
  const occurrence = primaryOccurrence(event);
  if (!occurrence || occurrence.time_unknown) return null;
  return minutesOfDay(occurrence.end_at) ?? eventStartMinutes(event);
}

export function isEventOnDay(event: Event, dayKeyValue: string): boolean {
  const occurrence = primaryOccurrence(event);
  if (!occurrence || occurrence.time_unknown || !occurrence.start_at) return false;
  const start = occurrence.start_at;
  // start_at уже в московском времени (контракт), сравниваем календарную часть.
  const match = /^(\d{4}-\d{2}-\d{2})/.exec(start);
  return Boolean(match && match[1] === dayKeyValue);
}
