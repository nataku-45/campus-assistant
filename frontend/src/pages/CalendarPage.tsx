import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api/client";
import type { ClassSession, Schedule } from "../api/types";
import { CertificateBadge } from "../components/Badges";
import { CalendarJump } from "../components/CalendarJump";
import { EventDrawer } from "../components/EventDrawer";
import { GroupSelect } from "../components/GroupSelect";
import { PlannerChat } from "../components/PlannerChat";
import { AlertIcon, CalendarIcon, ChevronDownIcon, ChevronRightIcon, ClockIcon, CloseIcon, MapPinIcon } from "../components/icons";
import { CardSkeletons, ErrorState } from "../components/PageState";
import type { CalendarDayContext } from "../lib/planner-chat";
import { useGroups } from "../context/GroupContext";
import { useAsync } from "../hooks/useAsync";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useMediaQuery } from "../hooks/useMediaQuery";
import {
  entriesForDay, findCalendarOverlaps, makeTimeline, minimumGridDayWidth,
  minuteFromDay, moscowMidnight, packTimeline, upcomingSessions,
} from "../lib/calendar";
import type { CalendarEventScope, CalendarOverlap, TimelineEntry } from "../lib/calendar";
import {
  dayAdd, dayFromIso, dayKey, formatDateTime, formatDayHeading, formatDayMonth, formatLongDate, formatTime, formatTimeRange,
  formatWeekSubtitle, formatWeekTitle, formatWeekdayShort, isToday, mondayOf, pluralMinutes, weekDays,
} from "../lib/date";
import type { Day } from "../lib/date";
import { eventWhenLabel, occurrenceWhenLabel } from "../lib/event";

type View = "day" | "week";
type Filter = "both" | "class" | "event";
type Selection = { day: Day; time: string | null; jump: boolean };
type OpenEvent = (eventId: string, occurrenceId?: string) => void;
const HOUR_HEIGHT = 56;
const MINUTE_PX = HOUR_HEIGHT / 60;
const DAY_MINUTES = 24 * 60;
const TIME_COLUMNS: Array<{ key: Filter; label: string }> = [
  { key: "both", label: "Пары и события" }, { key: "class", label: "Пары" }, { key: "event", label: "События" },
];
const EVENT_SCOPE_LABELS: Record<CalendarEventScope, string> = {
  all: "Все события", campus: "Мосполитех", city: "Москва",
};

function plural(count: number, one: string, few: string, many: string): string {
  const mod10 = Math.abs(count) % 10;
  const mod100 = Math.abs(count) % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

function absoluteTime(value: number): string {
  return new Date(value).toISOString();
}

function clock(value: number): string {
  return formatTime(absoluteTime(value));
}

function parseTime(value: string | null): number | null {
  if (!value || !/^([01]\d|2[0-3]):[0-5]\d$/.test(value)) return null;
  const [hour, minute] = value.split(":").map(Number);
  return hour * 60 + minute;
}

function matchDay(overlap: CalendarOverlap, start: number): boolean {
  const end = start + 86_400_000;
  return overlap.start < end && (overlap.end === null ? overlap.start >= start : overlap.end > start);
}

function entryOverlaps(entry: TimelineEntry, overlaps: CalendarOverlap[]) {
  return overlaps.filter((overlap) => (entry.kind === "event" ? overlap.occurrenceId === entry.occurrence.id : overlap.classId === entry.item.id) &&
    (overlap.start >= entry.start && (entry.end === null ? overlap.start === entry.start : overlap.start < entry.end)));
}

function matchKind(overlaps: CalendarOverlap[]): "interval" | "start" | null {
  if (overlaps.some(({ kind }) => kind === "interval")) return "interval";
  return overlaps.length ? "start" : null;
}

function statusText(kind: ReturnType<typeof matchKind>): string {
  if (kind === "interval") return "Пересечение";
  return kind === "start" ? "Начало попадает на пару" : "";
}

function overlapTime(overlap: CalendarOverlap): string {
  return overlap.end === null ? clock(overlap.start) : `${clock(overlap.start)}–${clock(overlap.end)}`;
}

function entryTitle(entry: TimelineEntry): string {
  return entry.kind === "class" ? entry.item.subject : entry.item.title;
}

function entryTime(entry: TimelineEntry): string {
  if (entry.kind === "event" && entry.occurrence.all_day) return "Без времени";
  return formatTimeRange(absoluteTime(entry.start), entry.end === null ? null : absoluteTime(entry.end));
}

function entryPlace(entry: TimelineEntry): string | null {
  return entry.kind === "class" ? entry.item.room : entry.item.location;
}

export function CalendarPage() {
  useDocumentTitle("Календарь");
  const { group } = useGroups();
  const wide = useMediaQuery("(min-width: 1160px)");
  const [viewOverride, setView] = useState<View | null>(null);
  const [eventScope, setEventScope] = useState<CalendarEventScope>("campus");
  const view = viewOverride ?? (wide ? "week" : "day");
  const [filter, setFilter] = useState<Filter>("both");
  const { calendarDay, setCalendarDay } = useOutletContext<CalendarDayContext>();
  const [selectionFocus, setSelectionFocus] = useState({ time: null as string | null, jump: false });
  const selected = useMemo(() => ({ day: calendarDay, ...selectionFocus }), [calendarDay, selectionFocus]);
  const [selectedEvent, setSelectedEvent] = useState<{ id: string; occurrenceId?: string } | null>(null);
  const week = mondayOf(selected.day);
  const from = dayKey(week);
  const to = dayKey(dayAdd(week, 6));
  const days = weekDays(week);
  const selectedKey = dayKey(selected.day);

  const scope = eventScope === "all" ? undefined : eventScope;
  const eventKey = `${from}:${eventScope}`;
  const scheduleKey = `${from}:${group?.id}`;
  const eventsState = useAsync(async () => ({ key: eventKey, events: await api.events({ from, to, scope }) }),
    [eventKey], { refreshMs: 60_000, enabled: filter !== "class" });
  const unknownState = useAsync(async () => ({ scope, events: await api.events({ time_unknown: true, scope }) }),
    [scope], { refreshMs: 60_000, enabled: filter !== "class" });
  const scheduleState = useAsync(async () => ({ key: scheduleKey, schedule: await api.schedule(group!.id, from, to) }),
    [scheduleKey], { enabled: Boolean(group), refreshMs: 60_000 });
  const schedule: Schedule | null = scheduleState.data?.key === scheduleKey ? scheduleState.data.schedule : null;
  const events = filter !== "class" && eventsState.data?.key === eventKey ? eventsState.data.events : null;
  const busy = (filter !== "class" && !events && !eventsState.error)
    || (Boolean(group) && !schedule && !scheduleState.error);
  const unknownEvents = unknownState.data && unknownState.data.scope === scope ? unknownState.data.events : [];
  const showTimeline = !busy || events !== null || schedule !== null;
  const timeline = useMemo(() => makeTimeline(schedule?.classes ?? [], events ?? []), [schedule, events]);
  const checkable = schedule?.state === "ready" || schedule?.state === "outside_coverage";
  const overlaps = useMemo(() => findCalendarOverlaps(timeline, checkable), [checkable, timeline]);
  const visibleTimeline = timeline.filter((entry) => filter === "both" || entry.kind === filter);
  const visibleOverlaps = filter === "class" ? [] : view === "day"
    ? overlaps.filter((item) => matchDay(item, moscowMidnight(selectedKey))) : overlaps;
  const openEvent: OpenEvent = (id, occurrenceId) => setSelectedEvent({ id, occurrenceId });
  const [selectedClass, setSelectedClass] = useState<ClassSession | null>(null);

  useEffect(() => {
    if (!selected.jump || busy) return;
    const frame = requestAnimationFrame(() => {
      const timeMarker = document.getElementById("cal-jump-target");
      const target = timeMarker ?? document.getElementById(`cal-day-${selectedKey}`);
      if (!target) return;
      target.focus({ preventScroll: true });
      target.scrollIntoView({ behavior: "auto", block: timeMarker ? "center" : "start", inline: "nearest" });
      setSelectionFocus((focus) => ({ ...focus, jump: false }));
    });
    return () => cancelAnimationFrame(frame);
  }, [selected, selectedKey, busy, view]);

  const setDay = (day: Day, time: string | null = null, jump = false) => {
    setCalendarDay(day);
    setSelectionFocus({ time, jump });
  };
  const classCount = schedule?.classes.length ?? 0;
  const exactCount = visibleOverlaps.filter((item) => item.kind === "interval").length;
  const startCount = visibleOverlaps.length - exactCount;
  const affected = new Set(overlaps.map((item) => item.occurrenceId)).size;
  const upcoming = upcomingSessions(timeline, moscowMidnight(from), Date.now());

  return (
    <div className="campus-calendar">
      <header className="calendar-hero">
        <div className="calendar-hero-copy">
          <span className="calendar-kicker">внеучебка · Московский Политех</span>
          <h1>Пары и события</h1>
          <p>Расписание вашей группы и события Политеха в одном месте.</p>
        </div>
        <div className="calendar-hero-actions">
          <Link to="/catalog?scope=city" className="btn btn-ghost">Афиша Москвы <ChevronRightIcon size={15} /></Link>
          <PlannerChat calendarDay={selected.day} defaultScope={eventScope} />
        </div>
      </header>

      <div className="calendar-stats" aria-label="Итоги недели">
        <article className="calendar-stat is-class">
          <span className="calendar-stat-icon" aria-hidden="true"><ClockIcon size={18} /></span>
          <div><strong>{schedule?.state === "ready" ? classCount : "—"}</strong><span>{plural(classCount, "пара", "пары", "пар")} на неделе</span></div>
        </article>
        <article className="calendar-stat is-event">
          <span className="calendar-stat-icon" aria-hidden="true"><CalendarIcon size={18} /></span>
          <div><strong>{events?.length ?? "—"}</strong><span>{plural(events?.length ?? 0, "событие", "события", "событий")} рядом</span></div>
        </article>
        <article className="calendar-stat is-alert">
          <span className="calendar-stat-icon" aria-hidden="true"><AlertIcon size={18} /></span>
          <div><strong>{schedule?.state === "ready" && events && !busy ? affected : "—"}</strong><span>{plural(affected, "накладка", "накладки", "накладок")}</span></div>
        </article>
      </div>

      <div className="calendar-layout">
      <section className="calendar-panel" aria-label="Календарь недели">
        <header className="calendar-panel-head">
          <div className="week-label">
            <span className="page-eyebrow">{group ? `Учебная группа ${group.code}` : EVENT_SCOPE_LABELS[eventScope]}</span>
            <h2 id="cal-week-heading">{view === "day" ? formatDayHeading(selected.day) : formatWeekTitle(week)}</h2>
            <p>{view === "day" ? formatWeekTitle(week) : formatWeekSubtitle(week)} · МСК</p>
          </div>
        </header>

        <CalendarJump selectedDay={selected.day} onJump={(day, time) => setDay(day, time, Boolean(time))} />
        <div className="calendar-week-strip" role="group" aria-label="Дни выбранной недели">
          {days.map((day) => {
            const key = dayKey(day);
            return <button key={key} type="button" aria-label={formatDayHeading(day)} aria-pressed={key === selectedKey}
              aria-current={isToday(day) ? "date" : undefined} onClick={() => setDay(day, null, view !== "day")}>
              <span>{formatWeekdayShort(day)}</span><strong>{day.d}</strong>
            </button>;
          })}
        </div>
        <div className="calendar-controls">
          <div className="view-switch" role="group" aria-label="Режим отображения календаря">
            <button type="button" className="view-switch-btn" aria-pressed={view === "day"} onClick={() => setView("day")}>День</button>
            <button type="button" className="view-switch-btn" aria-pressed={view === "week"} onClick={() => setView("week")}><CalendarIcon size={14} />Сетка</button>
          </div>
          <div className="calendar-filter" role="group" aria-label="Что показывать">
            {TIME_COLUMNS.map(({ key, label }) => <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)}>
              {key !== "both" ? <span className={`calendar-swatch is-${key}`} aria-hidden="true" /> : null}{label}
            </button>)}
          </div>
          {filter !== "class" && <details className="filter-menu">
            <summary className="filter-menu-trigger">{EVENT_SCOPE_LABELS[eventScope]} <ChevronDownIcon size={14} /></summary>
            <div className="filter-menu-list" role="listbox" aria-label="Афиша">
              {(["campus", "city", "all"] as const).map((key) => (
                <button key={key} type="button" role="option" aria-selected={eventScope === key}
                  onClick={(event) => {
                    setEventScope(key);
                    const menu = event.currentTarget.closest("details");
                    if (menu) menu.open = false;
                  }}>{EVENT_SCOPE_LABELS[key]}</button>
              ))}
            </div>
          </details>}
        </div>

        {!group && filter !== "event" && <div className="calendar-info calendar-onboarding">
          <div><strong>Добавьте свои пары</strong><p>Выберите группу, чтобы увидеть расписание и накладки.</p></div>
          <GroupSelect inline />
        </div>}
        {scheduleState.error && <div className="calendar-info" role="alert">
          <strong>Не удалось загрузить пары: {scheduleState.error.message}</strong>
          <button className="btn btn-sm" type="button" onClick={scheduleState.reload}>Повторить</button>
        </div>}

        {schedule && schedule.state !== "ready" && <div className="calendar-info" role="status">
          <div><strong>{schedule.state === "stale" ? "Расписание устарело" : schedule.state === "outside_coverage"
            ? "Расписание опубликовано не на все выбранные даты" : "Расписание группы недоступно"}</strong>
            <p>{schedule.state === "outside_coverage" ? "Показываем только пары и накладки в подтверждённом периоде."
              : "Сохранённые пары могут быть неактуальны. Накладки не проверены."}</p></div>
        </div>}
        {visibleOverlaps.length > 0 && <details className="calendar-overlaps">
          <summary>
            <span className="calendar-overlap-icon"><AlertIcon size={16} /></span>
            <span><strong>Накладки в расписании</strong><small>{exactCount ? `Пересечения: ${exactCount}` : ""}{exactCount && startCount ? " · " : ""}{startCount ? `Начало во время пары: ${startCount}` : ""}</small></span>
            <ChevronRightIcon size={17} />
          </summary>
          <ul>{visibleOverlaps.map((item, index) => {
            const day = dayFromIso(absoluteTime(item.start));
            return <li key={`${item.eventId}-${item.classId}-${index}`}>
              <span className={item.kind === "interval" ? "is-interval" : "is-start"}>{day ? `${formatDayMonth(day)}, ` : ""}{overlapTime(item)}</span>
              <div><button type="button" onClick={() => openEvent(item.eventId, item.occurrenceId)}>{item.eventTitle}</button><small>{item.classTitle}{item.kind === "start" ? " · время окончания события не указано" : ""}</small></div>
            </li>;
          })}</ul>
        </details>}
        {!showTimeline && <div className="calendar-skeleton skeleton" aria-label="Загружаем календарь" />}
        {showTimeline && filter !== "class" && eventsState.loading && <p className="calendar-loading" role="status">Загружаем мероприятия…</p>}
        {showTimeline && group && scheduleState.loading && <p className="calendar-loading" role="status">Загружаем пары…</p>}
        {filter !== "class" && eventsState.error && <ErrorState title="Не удалось загрузить мероприятия" message={eventsState.error.message} onRetry={eventsState.reload} />}
        {showTimeline && (view === "week"
          ? <WeekGrid days={days} entries={visibleTimeline} overlaps={overlaps} selected={selected} onOpen={openEvent} onClass={setSelectedClass} />
           : <DayAgenda days={[selected.day]} entries={visibleTimeline} overlaps={overlaps}
            selected={selected} onOpen={openEvent} onClass={setSelectedClass} />)}
      </section>

      <aside className="calendar-side" aria-label="Сводка и ближайшие события">
        <section className="calendar-week-summary" aria-labelledby="week-summary-heading">
          <div className="calendar-summary-head">
            <h2 id="week-summary-heading">Итоги недели</h2>
            <span>{formatWeekTitle(week)}</span>
          </div>
          {schedule?.synced_at && <p className="calendar-summary-synced">Расписание сверено: {formatDateTime(schedule.synced_at)}</p>}
        </section>
        {filter !== "class" && <section className="side-events" aria-labelledby="side-events-heading">
          <div className="side-events-head"><h2 id="side-events-heading">Ближайшие события</h2><Link to={`/catalog?scope=${eventScope}`}>Все</Link></div>
          {upcoming.length ? <ul>{upcoming.map(({item: event, occurrence}) => (
            <li key={event.id}>
              <button type="button" onClick={() => openEvent(event.id, occurrence.id)}>
                <span className="side-event-date">{formatDayMonth((occurrence.start_at ? dayFromIso(occurrence.start_at) : null) ?? selected.day)}</span>
                <span className="side-event-title">{event.title}</span>
                <span className="side-event-meta">{occurrenceWhenLabel(occurrence)}</span>
              </button>
            </li>
          ))}</ul> : <p className="side-events-empty">{events ? "На выбранной неделе нет предстоящих событий." : eventsState.error ? "События недоступны." : "Загружаем события…"}</p>}
        </section>}
      </aside>
      </div>

      {filter !== "class" && <section className="unknown-section" aria-labelledby="unknown-heading">
        <div className="unknown-section-head"><h2 id="unknown-heading">Дата уточняется</h2><p>Эти события появятся в календаре, когда организатор объявит дату.</p></div>
        {unknownState.loading ? <CardSkeletons count={2} /> : unknownState.error ? <ErrorState message={unknownState.error.message} onRetry={unknownState.reload} /> :
          unknownEvents.length ? <div className="unknown-grid">{unknownEvents.map((event) => (
            <button key={event.id} type="button" className="unknown-card" onClick={() => openEvent(event.id)}>
              <span className="unknown-card-time">{EVENT_SCOPE_LABELS[event.scope]} · Дата уточняется</span><span className="unknown-card-title">{event.title}</span>
              <span className="unknown-card-meta">{event.location ?? event.organization?.name ?? "Место не указано"}</span>
              <CertificateBadge status={event.certificate.status} />
            </button>
          ))}</div> : <div className="unknown-empty">Таких анонсов пока нет.</div>}
      </section>}
      {selectedEvent && <EventDrawer eventId={selectedEvent.id} occurrenceId={selectedEvent.occurrenceId} onClose={() => setSelectedEvent(null)} />}
      {selectedClass && <ClassDetail lesson={selectedClass} groupCode={group?.code} onClose={() => setSelectedClass(null)} />}
    </div>
  );
}

interface TimelineProps {
  days: Day[];
  entries: TimelineEntry[];
  overlaps: CalendarOverlap[];
  selected: Selection;
  onOpen: OpenEvent;
  onClass: (lesson: ClassSession) => void;
}

function WeekGrid({ days, entries, overlaps, selected, onOpen, onClass }: TimelineProps) {
  const columns = days.map((day) => {
    const key = dayKey(day);
    const start = moscowMidnight(key);
    return { day, key, start, entries: entriesForDay(entries, start) };
  });
  const selectedTime = parseTime(selected.time);
  let first = Math.min(8 * 60, selectedTime ?? 8 * 60);
  let last = Math.max(21 * 60, (selectedTime ?? 20 * 60) + 30);
  for (const col of columns) for (const entry of col.entries) {
    if (entry.kind === "event" && entry.occurrence.all_day) continue;
    first = Math.min(first, Math.max(0, minuteFromDay(entry.start, col.start)));
    last = Math.max(last, Math.min(DAY_MINUTES, minuteFromDay(entry.end ?? entry.start, col.start) + 35));
  }
  first = Math.floor(first / 60) * 60;
  last = Math.min(DAY_MINUTES, Math.ceil(last / 60) * 60);
  const total = (last - first) * MINUTE_PX;
  const canvas = total + (last === DAY_MINUTES ? 42 : 0);
  const y = (value: number) => Math.max(0, Math.min(total, (value - first) * MINUTE_PX));
  const labels = Array.from({ length: (last - first) / 60 }, (_, i) => first / 60 + i);
  const selectedKey = dayKey(selected.day);
  const untimed = columns.some((col) => col.entries.some((entry) => entry.kind === "event" && entry.occurrence.all_day));
  const gridDays = columns.map((col) => {
    const packed = packTimeline(col.entries.flatMap((entry) => {
      if (entry.kind === "event" && entry.occurrence.all_day) return [];
      const top = y(minuteFromDay(entry.start, col.start));
      // Unknown end is a point, given just enough visual space to be interactive.
      const end = entry.end === null ? top : y(minuteFromDay(entry.end, col.start));
      return [{ entry, top, bottom: Math.min(canvas, Math.max(top + 42, end)) }];
    }));
    return { ...col, packed, minWidth: minimumGridDayWidth(packed) };
  });
  const gridStyle = {
    "--hour-height": `${HOUR_HEIGHT}px`, "--grid-height": `${canvas}px`,
    "--cal-day-columns": gridDays.map(({ minWidth }) => `minmax(${minWidth}px, 1fr)`).join(" "),
    minWidth: `calc(var(--cal-time-width) + ${gridDays.reduce((width, day) => width + day.minWidth, 0)}px)`,
  } as CSSProperties;

  return <>
    {gridDays.some(({ minWidth }) => minWidth > 116) && <p className="calendar-loading">Дни с параллельными событиями расширены. Прокрутите сетку вбок или откройте день.</p>}
    <div className="calendar-frame">
    <div className="calendar-scroll" role="region" aria-label="Недельная сетка" tabIndex={0}>
      <div className="calendar-grid" style={gridStyle}>
        <div className="cal-head">
          <div className="cal-head-time">МСК</div>
          {columns.map(({ day, key }) => <div key={key} id={`cal-day-${key}`} tabIndex={-1}
            className={`cal-head-day${isToday(day) ? " is-today" : ""}${key === selectedKey ? " is-selected" : ""}`}>
            <span className="cal-head-weekday">{formatWeekdayShort(day)}</span>
            <span className="cal-head-date">{formatDayMonth(day)}</span>
            {isToday(day) && <span className="cal-head-today-badge">Сегодня</span>}
          </div>)}
        </div>
        {untimed && <div className="cal-untimed">
          <div className="cal-head-time" title="События, для которых известна дата, но не часы">Дата</div>
          {columns.map((col) => <div key={col.key} className="cal-untimed-cell">{col.entries.map((entry) => entry.kind === "event" && entry.occurrence.all_day ?
            <button type="button" key={entry.key} title={`${EVENT_SCOPE_LABELS[entry.item.scope]} · ${eventWhenLabel(entry.item)}`} onClick={() => onOpen(entry.item.id, entry.occurrence.id)}>{entry.item.title}</button> : null)}</div>)}
        </div>}
        <div className="cal-body">
          <div className="cal-times" aria-hidden="true">{labels.map((hour, i) => <span className="cal-time-label" key={hour} style={{ top: i * HOUR_HEIGHT }}>{String(hour).padStart(2, "0")}:00</span>)}</div>
          {gridDays.map((col) => {
            const dayOverlaps = overlaps.filter((item) => matchDay(item, col.start));
            return <div key={col.key} className={`cal-day${col.key === selectedKey ? " is-selected" : ""}`}>
              {dayOverlaps.map((item, index) => {
                const top = y(minuteFromDay(item.start, col.start));
                const bottom = item.end === null ? top : y(minuteFromDay(item.end, col.start));
                return <div key={`${item.eventId}-${item.classId}-${index}`} className={`cal-overlap-band is-${item.kind}`}
                  style={{ top, height: item.kind === "start" ? 2 : Math.max(2, bottom - top) }} aria-hidden="true" />;
              })}
              {col.packed.map(({ entry, column, columns: count, top, bottom }) => {
                const overlap = matchKind(entryOverlaps(entry, dayOverlaps));
                const style = { top, height: bottom - top, left: `calc(${100 * column / count}% + 3px)`, width: `calc(${100 / count}% - 6px)` };
                return <GridCard key={entry.key} entry={entry} style={style} overlap={overlap} onOpen={onOpen} onClass={onClass} />;
              })}
              {col.key === selectedKey && selectedTime !== null && <div id="cal-jump-target" tabIndex={-1} className="cal-focus-line"
                aria-label={`Выбранное время ${selected.time}, МСК`} style={{ top: y(selectedTime) }}><span>{selected.time}</span></div>}
            </div>;
          })}
        </div>
      </div>
    </div>
  </div></>;
}

function GridCard({ entry, style, overlap, onOpen, onClass }: { entry: TimelineEntry; style: CSSProperties;
  overlap: ReturnType<typeof matchKind>; onOpen: OpenEvent; onClass: (lesson: ClassSession) => void }) {
  const label = `${entry.kind === "class" ? "Пара" : EVENT_SCOPE_LABELS[entry.item.scope]} · ${entryTime(entry)} · ${entryTitle(entry)}${entryPlace(entry) ? ` · ${entryPlace(entry)}` : ""}${overlap ? ` · ${statusText(overlap)}` : ""}`;
  const className = `cal-card is-${entry.kind}${overlap ? ` has-${overlap}` : ""}`;
  const content = <>
    <span className="cal-card-time">{overlap && <AlertIcon size={12} />} {entryTime(entry)}</span>
    <span className="cal-card-title">{entryTitle(entry)}</span>
    {bottomFits(style.height) && entryPlace(entry) && <span className="cal-card-place">{entryPlace(entry)}</span>}
  </>;
  return <button type="button" className={className} style={style} title={label} aria-label={label}
    onClick={() => entry.kind === "class" ? onClass(entry.item) : onOpen(entry.item.id, entry.occurrence.id)}>{content}</button>;
}

function bottomFits(height: CSSProperties["height"]): boolean {
  return typeof height === "number" && height >= 64;
}

function DayAgenda({ days, entries, overlaps, selected, onOpen, onClass }: TimelineProps) {
  const targetTime = parseTime(selected.time);
  return <div className="day-list">{days.map((day) => {
    const key = dayKey(day);
    const dayStart = moscowMidnight(key);
    const dated = entriesForDay(entries, dayStart);
    const rows = [
      ...dated.filter((entry) => entry.kind === "class" || !entry.occurrence.all_day),
      ...dated.filter((entry) => entry.kind === "event" && entry.occurrence.all_day),
    ];
    const dayOverlaps = overlaps.filter((item) => matchDay(item, dayStart));
    const active = key === dayKey(selected.day);
    const target = active && targetTime !== null ? dayStart + targetTime * 60_000 : null;
    const marker = <div id="cal-jump-target" tabIndex={-1} className="day-jump-marker"><ClockIcon size={14} /> {selected.time} · выбранное время, МСК</div>;
    const before = target === null ? -1 : rows.findIndex((entry) => entry.end !== null ? entry.end > target : entry.start >= target);
    const groups = target === null ? groupCityRows(rows) : rows.map((row) => ({ title: "", location: "", rows: [row] }));
    const renderRow = (entry: TimelineEntry) => <ListRow key={entry.key} entry={entry}
      overlap={matchKind(entryOverlaps(entry, dayOverlaps))} onOpen={onOpen} onClass={onClass} />;
    return <section key={key} id={`cal-day-${key}`} tabIndex={-1} className={`day-card${active ? " is-selected" : ""}`} aria-label={formatDayHeading(day)}>
      <header className="day-card-head"><h3>{formatDayHeading(day)}</h3>{isToday(day) && <span className="cal-head-today-badge">Сегодня</span>}</header>
      <div className="day-card-list">
        {!rows.length && <p className="day-empty">В этом разделе ничего не запланировано</p>}
        {groups.map((item, index) => <div key={item.rows[0].key} className="day-row-wrap">
          {target !== null && index === before && marker}
          {item.rows.length > 1 ? <details className="calendar-event-group">
            <summary><span><strong>{item.title}</strong>{item.location && <small>{item.location}</small>}</span>
              <span className="calendar-group-count">Вариантов: {item.rows.length}</span></summary>
            <div className="calendar-group-rows">{item.rows.map(renderRow)}</div>
          </details> : renderRow(item.rows[0])}
        </div>)}
        {target !== null && before < 0 && marker}
      </div>
    </section>;
  })}</div>;
}

function groupCityRows(rows: TimelineEntry[]) {
  const groups = new Map<string, { title: string; location: string; rows: TimelineEntry[] }>();
  for (const entry of rows) {
    const city = entry.kind === "event" && entry.item.scope === "city";
    const booking = city && /^беседка\s*№\s*\d+/i.test(entry.item.title);
    const title = booking ? "Бронирование беседок" : entryTitle(entry);
    const place = entryPlace(entry) ?? "";
    const location = booking ? (place.includes(",") ? place.slice(place.indexOf(",") + 1).trim()
      : place.replace(/^беседка\s*№\s*\d+\s*/i, "")) : place;
    const key = city ? JSON.stringify([title, location]) : entry.key;
    const group = groups.get(key);
    if (group) group.rows.push(entry);
    else groups.set(key, { title, location, rows: [entry] });
  }
  return [...groups.values()];
}

function ListRow({ entry, overlap, onOpen, onClass }: { entry: TimelineEntry; overlap: ReturnType<typeof matchKind>;
  onOpen: OpenEvent; onClass: (lesson: ClassSession) => void }) {
  const content: ReactNode = <>
    <span className="day-row-time">{entryTime(entry)}</span>
    <span className="day-row-main"><span className="day-row-type">{entry.kind === "class" ? entry.item.kind ?? "Пара" : EVENT_SCOPE_LABELS[entry.item.scope]}</span>
      <span className="day-row-title">{entryTitle(entry)}</span>
      {(entryPlace(entry) || (entry.kind === "event" && entry.item.organization?.name)) && <span className="day-row-meta">
        {[entryPlace(entry), entry.kind === "event" ? entry.item.organization?.name : null].filter(Boolean).join(" · ")}
      </span>}
      {overlap && <span className={`day-row-flag is-${overlap}`}><AlertIcon size={13} />{statusText(overlap)}</span>}
    </span>
  </>;
  const className = `day-row is-${entry.kind}${overlap ? ` has-${overlap}` : ""}`;
  return <button type="button" className={className}
    onClick={() => entry.kind === "class" ? onClass(entry.item) : onOpen(entry.item.id, entry.occurrence.id)}>
    {content}<ChevronRightIcon size={15} className="day-row-chevron" /></button>;
}

function ClassDetail({ lesson, groupCode, onClose }: { lesson: ClassSession; groupCode?: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    node?.showModal();
    return () => { if (node?.open) node.close(); };
  }, []);
  const day = dayFromIso(lesson.start_at);
  const duration = Math.round((Date.parse(lesson.end_at) - Date.parse(lesson.start_at)) / 60_000);
  const rooms = lesson.room?.split(/[,;]\s*/).filter(Boolean) ?? [];
  const mapRooms = rooms.filter((room) => /\d/u.test(room));
  return <dialog ref={dialog} className="class-detail" aria-labelledby="class-detail-title"
    onCancel={(event) => { event.preventDefault(); onClose(); }}
    onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <div>
      <header className="class-detail-head">
        <div><span className="page-eyebrow">{lesson.kind ?? "Учебная пара"}</span><h2 id="class-detail-title">{lesson.subject}</h2></div>
        <button type="button" className="icon-btn" aria-label="Закрыть сведения о паре" onClick={onClose}><CloseIcon size={18} /></button>
      </header>
      <dl className="meta-list">
        <div className="meta-item"><dt>Когда</dt><dd>{day ? `${formatLongDate(day)} · ` : ""}{formatTimeRange(lesson.start_at, lesson.end_at)} МСК</dd></div>
        {duration > 0 && <div className="meta-item"><dt>Длительность</dt><dd>{duration} {pluralMinutes(duration)}</dd></div>}
        <div className="meta-item"><dt>Группа</dt><dd>{groupCode ?? "Не выбрана"}</dd></div>
        <div className="meta-item"><dt>Аудитория</dt><dd>{lesson.room ?? "Не указана"}</dd></div>
      </dl>
      {mapRooms.length > 0 && <div className="class-detail-rooms" role="group" aria-label="Найти аудиторию на карте">
        {mapRooms.map((room) => <Link key={room} className="btn btn-primary" to={`/buildings?view=search&q=${encodeURIComponent(room)}`}>
          <MapPinIcon size={16} /> {room} на карте
        </Link>)}
      </div>}
    </div>
  </dialog>;
}
