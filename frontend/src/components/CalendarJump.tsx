import { useId, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import {
  dayAdd,
  dayKey,
  formatDayHeading,
  formatLongDate,
  formatWeekdayLong,
  formatWeekdayShort,
  sameDay,
  todayInMoscow,
  weekdayIndex,
} from "../lib/date";
import type { Day } from "../lib/date";
import { CalendarIcon, ChevronDownIcon, ChevronLeftIcon, ChevronRightIcon, ClockIcon } from "./icons";
import "../styles/calendar-jump.css";

const MONTHS = [
  "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
  "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
];
const FIRST_YEAR = 1000;
const LAST_YEAR = 9998;
const TIME_PATTERN = /^([01]\d|2[0-3]):[0-5]\d$/;

/** Keeps typing predictable and clamps impossible values: 9999 → 23:59. */
function maskTime(raw: string): string {
  const digits = raw.replace(/\D/g, "").slice(0, 4);
  if (!digits) return "";
  if (digits.length === 1) return Number(digits) > 2 ? `0${digits}` : digits;
  const hour = Math.min(23, Number(digits.slice(0, 2)));
  if (digits.length === 2) return String(hour).padStart(2, "0");
  const rest = digits.slice(2);
  if (rest.length === 1) {
    const first = Number(rest) > 5 ? 0 : Number(rest);
    return `${String(hour).padStart(2, "0")}:${first}`;
  }
  const minute = Math.min(59, Number(rest));
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

interface CalendarJumpProps {
  selectedDay: Day;
  onJump: (day: Day, time: string | null) => void;
}

function supportedYear(year: number): boolean {
  return Number.isInteger(year) && year >= FIRST_YEAR && year <= LAST_YEAR;
}

function offsetMonth(day: Day, offset: number): Day {
  const index = day.y * 12 + day.m - 1 + offset;
  const y = Math.floor(index / 12);
  const m = index % 12 + 1;
  const last = dayAdd(m === 12 ? { y: y + 1, m: 1, d: 1 } : { y, m: m + 1, d: 1 }, -1);
  return { y, m, d: Math.min(day.d, last.d) };
}

/** On confirmation `time` is a plain Moscow HH:MM string, or null if omitted. */
export function CalendarJump({ selectedDay, onJump }: CalendarJumpProps) {
  const id = useId();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLFormElement>(null);
  const wantsGridFocus = useRef(false);
  const [open, setOpen] = useState(false);
  const [selection, setSelection] = useState(selectedDay);
  const [cursor, setCursor] = useState(selectedDay);
  const [time, setTime] = useState("");
  const [timeError, setTimeError] = useState("");

  const first = { ...cursor, d: 1 };
  const gridStart = dayAdd(first, -weekdayIndex(first));
  const cursorKey = dayKey(cursor);
  const today = todayInMoscow();
  const monthLabel = `${MONTHS[cursor.m - 1]} ${cursor.y}`;

  useLayoutEffect(() => {
    if (!open || !wantsGridFocus.current) return;
    wantsGridFocus.current = false;
    panelRef.current?.querySelector<HTMLButtonElement>(`button[data-day="${cursorKey}"]`)?.focus();
  }, [open, cursorKey]);

  function openPicker() {
    setSelection(selectedDay);
    setCursor(selectedDay);
    setTime("");
    setTimeError("");
    setOpen(true);
  }

  function closePicker() {
    setOpen(false);
    triggerRef.current?.focus({ preventScroll: true });
  }

  function moveCursor(day: Day, focusGrid = false) {
    if (!supportedYear(day.y)) return;
    wantsGridFocus.current = focusGrid && !sameDay(cursor, day);
    setCursor(day);
  }

  function chooseDay(day: Day) {
    setSelection(day);
    moveCursor(day, true);
  }

  function handleGridKey(event: KeyboardEvent<HTMLButtonElement>, day: Day) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    let target: Day;
    switch (event.key) {
      case "ArrowLeft": target = dayAdd(day, -1); break;
      case "ArrowRight": target = dayAdd(day, 1); break;
      case "ArrowUp": target = dayAdd(day, -7); break;
      case "ArrowDown": target = dayAdd(day, 7); break;
      case "Home": target = dayAdd(day, -weekdayIndex(day)); break;
      case "End": target = dayAdd(day, 6 - weekdayIndex(day)); break;
      case "PageUp": target = offsetMonth(day, event.shiftKey ? -12 : -1); break;
      case "PageDown": target = offsetMonth(day, event.shiftKey ? 12 : 1); break;
      default: return;
    }
    event.preventDefault();
    moveCursor(target, true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (time && !TIME_PATTERN.test(time)) {
      setTimeError("Введите время в формате ЧЧ:ММ, например 18:30.");
      return;
    }
    closePicker();
    onJump(selection, time || null);
  }

  return (
    <div className="calendar-jump">
      <button
        type="button"
        className="calendar-jump__trigger"
        ref={triggerRef}
        aria-controls={`${id}-panel`}
        aria-expanded={open}
        onClick={open ? closePicker : openPicker}
      >
        <CalendarIcon size={18} />
        <span>{formatDayHeading(selectedDay)}</span>
        <ChevronDownIcon size={18} />
      </button>
        <form className="calendar-jump__body" ref={panelRef} id={`${id}-panel`} hidden={!open} onSubmit={submit}
          aria-label="Выбор даты и времени"
          onKeyDown={(event) => {
            if (event.key !== "Escape") return;
            event.preventDefault();
            closePicker();
        }}
        >
          <div className="calendar-jump__navigation">
            <strong id={`${id}-month`} aria-live="polite">{monthLabel}</strong>
            <button
              type="button"
              className="calendar-jump__icon"
              aria-label="Предыдущий месяц"
              disabled={cursor.y === FIRST_YEAR && cursor.m === 1}
              onClick={() => moveCursor(offsetMonth(cursor, -1))}
            >
              <ChevronLeftIcon size={19} />
            </button>
            <button
              type="button"
              className="calendar-jump__icon"
              aria-label="Следующий месяц"
              disabled={cursor.y === LAST_YEAR && cursor.m === 12}
              onClick={() => moveCursor(offsetMonth(cursor, 1))}
            >
              <ChevronRightIcon size={19} />
            </button>
          </div>
          <p className="calendar-jump__sr-only" id={`${id}-keyboard`}>
            Стрелки перемещают по дням, Page Up и Page Down — по месяцам, вместе с Shift — по годам. Нажмите Enter, чтобы выбрать день.
          </p>
          <div className="calendar-jump__grid" role="grid" aria-labelledby={`${id}-month`} aria-describedby={`${id}-keyboard`}>
            <div className="calendar-jump__row calendar-jump__row--head" role="row">
              {Array.from({ length: 7 }, (_, col) => {
                const day = dayAdd(gridStart, col);
                return <span key={col} role="columnheader" aria-label={formatWeekdayLong(day)}>{formatWeekdayShort(day)}</span>;
              })}
            </div>
            {Array.from({ length: 6 }, (_, row) => (
              <div className="calendar-jump__row" role="row" key={row}>
                {Array.from({ length: 7 }, (_, col) => {
                  const day = dayAdd(gridStart, row * 7 + col);
                  const key = dayKey(day);
                  if (!supportedYear(day.y)) return <div key={key} role="gridcell" />;
                  const label = `${formatWeekdayLong(day)}, ${formatLongDate(day)}`;
                  return (
                    <div className="calendar-jump__cell" role="gridcell" key={key} aria-selected={sameDay(selection, day)}>
                      <button
                        type="button"
                        className="calendar-jump__day"
                        aria-label={label}
                        aria-current={sameDay(today, day) ? "date" : undefined}
                        data-outside={day.m !== cursor.m || undefined}
                        data-day={key}
                        tabIndex={key === cursorKey ? 0 : -1}
                        onClick={() => chooseDay(day)}
                        onKeyDown={(event) => handleGridKey(event, day)}
                      >
                        {day.d}
                      </button>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>

          <div className="calendar-jump__time">
            <label htmlFor={`${id}-time`}>
              <strong>Время <span>· МСК</span></strong>
              <small>{time ? "Московское время" : "Необязательно"}</small>
            </label>
            <span className="calendar-jump__time-field">
              <input id={`${id}-time`} type="text" inputMode="numeric" maxLength={5} placeholder="—:—" value={time}
                aria-invalid={Boolean(timeError)} aria-describedby={`${id}-time-error`}
                onChange={(event) => {
                  const masked = maskTime(event.target.value);
                  setTime(masked);
                  if (timeError && TIME_PATTERN.test(masked)) setTimeError("");
                }}
                onBlur={() => setTimeError(time && !TIME_PATTERN.test(time)
                  ? "Введите время в формате ЧЧ:ММ, например 18:30." : "")} />
              <ClockIcon size={17} />
            </span>
          </div>
          {timeError && <p className="calendar-jump__time-error" id={`${id}-time-error`} role="alert">{timeError}</p>}

          <footer className="calendar-jump__footer">
            <output aria-live="polite">{formatLongDate(selection)}{time && TIME_PATTERN.test(time) ? ` · ${time} МСК` : ""}</output>
            <div className="calendar-jump__actions">
              <button type="button" onClick={() => { setSelection(today); moveCursor(today); }}>Сегодня</button>
              <button type="submit" disabled={Boolean(time) && !TIME_PATTERN.test(time)}>Перейти</button>
            </div>
          </footer>
        </form>
    </div>
  );
}
