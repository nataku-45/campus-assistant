/* ---------------------------------------------------------------------------
   Работа с датами. Все даты — в Europe/Moscow (+03:00) через Intl.
   Дата-только значения (день недели, границы недели) считаются как
   календарные дни, без сдвигов часового пояса.
--------------------------------------------------------------------------- */

export const MOSCOW_TZ = "Europe/Moscow";
const MSK_OFFSET_MS = 3 * 60 * 60 * 1000;

export interface Day {
  y: number;
  m: number; // 1–12
  d: number;
}

export interface MskDateTime {
  y: number;
  m: number;
  d: number;
  hour: number;
  minute: number;
}

const partsFormatter = new Intl.DateTimeFormat("en-GB", {
  timeZone: MOSCOW_TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

const timeFormatter = new Intl.DateTimeFormat("ru-RU", {
  timeZone: MOSCOW_TZ,
  hour: "2-digit",
  minute: "2-digit",
});

const dayMonthFormatter = new Intl.DateTimeFormat("ru-RU", {
  timeZone: MOSCOW_TZ,
  day: "numeric",
  month: "long",
});

const monthFormatter = new Intl.DateTimeFormat("ru-RU", {
  timeZone: MOSCOW_TZ,
  day: "numeric",
  month: "long",
});

const longDateFormatter = new Intl.DateTimeFormat("ru-RU", {
  timeZone: MOSCOW_TZ,
  day: "numeric",
  month: "long",
  year: "numeric",
});

const dateTimeFormatter = new Intl.DateTimeFormat("ru-RU", {
  timeZone: MOSCOW_TZ,
  day: "numeric",
  month: "long",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

const weekdayShortFormatter = new Intl.DateTimeFormat("ru-RU", {
  timeZone: MOSCOW_TZ,
  weekday: "short",
});

const weekdayLongFormatter = new Intl.DateTimeFormat("ru-RU", {
  timeZone: MOSCOW_TZ,
  weekday: "long",
});

/** Дата «московской полуночи» для календарного дня. */
export function dayDate(day: Day): Date {
  return new Date(Date.UTC(day.y, day.m - 1, day.d) - MSK_OFFSET_MS);
}

export function mskParts(iso: string): MskDateTime | null {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  const values: Record<string, string> = {};
  for (const part of partsFormatter.formatToParts(date)) {
    if (part.type !== "literal") values[part.type] = part.value;
  }
  return {
    y: Number(values.year),
    m: Number(values.month),
    d: Number(values.day),
    hour: Number(values.hour),
    minute: Number(values.minute),
  };
}

export function todayInMoscow(): Day {
  const parts = partsFormatter.formatToParts(new Date());
  const values: Record<string, string> = {};
  for (const part of parts) {
    if (part.type !== "literal") values[part.type] = part.value;
  }
  return { y: Number(values.year), m: Number(values.month), d: Number(values.day) };
}

export function dayFromIso(iso: string): Day | null {
  const parts = mskParts(iso);
  if (!parts) return null;
  return { y: parts.y, m: parts.m, d: parts.d };
}

export function dayKey(day: Day): string {
  return `${String(day.y).padStart(4, "0")}-${String(day.m).padStart(2, "0")}-${String(day.d).padStart(2, "0")}`;
}

export function parseDayKey(value: string): Day | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;
  return { y: Number(match[1]), m: Number(match[2]), d: Number(match[3]) };
}

export function dayAdd(day: Day, days: number): Day {
  const date = new Date(Date.UTC(day.y, day.m - 1, day.d) + days * 24 * 60 * 60 * 1000);
  return { y: date.getUTCFullYear(), m: date.getUTCMonth() + 1, d: date.getUTCDate() };
}

/** 0 — понедельник … 6 — воскресенье. */
export function weekdayIndex(day: Day): number {
  const date = new Date(Date.UTC(day.y, day.m - 1, day.d));
  return (date.getUTCDay() + 6) % 7;
}

export function mondayOf(day: Day): Day {
  return dayAdd(day, -weekdayIndex(day));
}

export function sameDay(a: Day, b: Day): boolean {
  return a.y === b.y && a.m === b.m && a.d === b.d;
}

export function isToday(day: Day): boolean {
  return sameDay(day, todayInMoscow());
}

export function weekDays(weekStart: Day): Day[] {
  return Array.from({ length: 7 }, (_, index) => dayAdd(weekStart, index));
}

/** Название месяца в родительном падеже: «ноября». */
export function formatMonth(day: Day): string {
  for (const part of monthFormatter.formatToParts(dayDate(day))) {
    if (part.type === "month") return part.value;
  }
  return "";
}

export function formatDayMonth(day: Day): string {
  return dayMonthFormatter.format(dayDate(day));
}

export function formatLongDate(day: Day): string {
  return longDateFormatter.format(dayDate(day));
}

export function formatWeekdayShort(day: Day): string {
  return weekdayShortFormatter.format(dayDate(day)).replace(".", "");
}

export function formatWeekdayLong(day: Day): string {
  return weekdayLongFormatter.format(dayDate(day));
}

export function formatDayHeading(day: Day): string {
  const weekday = formatWeekdayLong(day);
  return `${weekday.charAt(0).toUpperCase()}${weekday.slice(1)}, ${formatDayMonth(day)}`;
}

/** «16–22 ноября» / «30 ноября – 6 декабря». */
export function formatWeekTitle(weekStart: Day): string {
  const weekEnd = dayAdd(weekStart, 6);
  if (weekStart.m === weekEnd.m && weekStart.y === weekEnd.y) {
    return `${weekStart.d}–${weekEnd.d} ${formatMonth(weekEnd)}`;
  }
  return `${formatDayMonth(weekStart)} – ${formatDayMonth(weekEnd)}`;
}

/** «16 ноября — 22 ноября 2026». */
export function formatWeekSubtitle(weekStart: Day): string {
  const weekEnd = dayAdd(weekStart, 6);
  return `${formatDayMonth(weekStart)} — ${formatDayMonth(weekEnd)} ${weekEnd.y}`;
}

export function formatTime(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return timeFormatter.format(date);
}

export function formatTimeRange(startIso: string | null, endIso: string | null): string {
  const start = formatTime(startIso);
  const end = formatTime(endIso);
  if (!start) return "";
  return end ? `${start}–${end}` : start;
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return dateTimeFormatter.format(date);
}

export function formatDateTimeShort(iso: string | null): string {
  if (!iso) return "";
  const day = dayFromIso(iso);
  if (!day) return "";
  const time = formatTime(iso);
  return time ? `${formatDayMonth(day)}, ${time}` : formatDayMonth(day);
}

/** «16 ноября, 10:00–11:30» — без дублирования времени. */
export function formatDateRange(startIso: string | null, endIso: string | null): string {
  const day = startIso ? dayFromIso(startIso) : null;
  const range = formatTimeRange(startIso, endIso);
  if (!day) return range || "Время уточняется";
  return range ? `${formatDayMonth(day)}, ${range}` : formatDayMonth(day);
}

export function minutesOfDay(iso: string | null): number | null {
  if (!iso) return null;
  const parts = mskParts(iso);
  if (!parts) return null;
  return parts.hour * 60 + parts.minute;
}

/** ISO → значение для <input type="datetime-local"> в московском времени. */
export function isoToDateTimeLocal(iso: string | null): string {
  if (!iso) return "";
  const parts = mskParts(iso);
  if (!parts) return "";
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${parts.y}-${pad(parts.m)}-${pad(parts.d)}T${pad(parts.hour)}:${pad(parts.minute)}`;
}

/** Значение datetime-local (московское) → ISO с +03:00. */
export function dateTimeLocalToIso(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(trimmed)) return `${trimmed}:00+03:00`;
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/.test(trimmed)) return `${trimmed}+03:00`;
  return trimmed;
}

export function isValidHttpUrl(value: string | null): value is string {
  if (!value) return false;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function pluralMinutes(minutes: number): string {
  const mod10 = minutes % 10;
  const mod100 = minutes % 100;
  if (mod10 === 1 && mod100 !== 11) return "минута";
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return "минуты";
  return "минут";
}
