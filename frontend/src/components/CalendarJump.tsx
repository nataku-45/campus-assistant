import { useId, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, MouseEvent } from "react";
import {
  dayAdd,
  dayKey,
  formatLongDate,
  formatWeekdayLong,
  formatWeekdayShort,
  sameDay,
  todayInMoscow,
  weekdayIndex,
} from "../lib/date";
import type { Day } from "../lib/date";
import { CalendarIcon, ChevronLeftIcon, ChevronRightIcon, CloseIcon } from "./icons";
import "../styles/calendar-jump.css";

const MONTHS = [
  "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
  "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
];
const FIRST_YEAR = 1000;
const LAST_YEAR = 9998;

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
  const dialogRef = useRef<HTMLDialogElement>(null);
  const wantsGridFocus = useRef(false);
  const startsOnBackdrop = useRef(false);
  const [open, setOpen] = useState(false);
  const [selection, setSelection] = useState(selectedDay);
  const [cursor, setCursor] = useState(selectedDay);
  const [year, setYear] = useState(String(selectedDay.y));
  const [time, setTime] = useState("");

  const first = { ...cursor, d: 1 };
  const gridStart = dayAdd(first, -weekdayIndex(first));
  const cursorKey = dayKey(cursor);
  const today = todayInMoscow();

  useLayoutEffect(() => {
    if (!open || !wantsGridFocus.current) return;
    wantsGridFocus.current = false;
    dialogRef.current?.querySelector<HTMLButtonElement>(`button[data-day="${cursorKey}"]`)?.focus({ preventScroll: true });
  }, [open, cursorKey]);

  function openPicker() {
    const dialog = dialogRef.current;
    if (!dialog || dialog.open) return;
    setSelection(selectedDay);
    setCursor(selectedDay);
    setYear(String(selectedDay.y));
    setTime("");
    startsOnBackdrop.current = false;
    wantsGridFocus.current = true;
    dialog.showModal();
    setOpen(true);
  }

  function closePicker() {
    dialogRef.current?.close();
    setOpen(false);
    triggerRef.current?.focus({ preventScroll: true });
  }

  function moveCursor(day: Day, focusGrid = false) {
    if (!supportedYear(day.y)) return;
    wantsGridFocus.current = focusGrid && !sameDay(cursor, day);
    setCursor(day);
    setYear(String(day.y));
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

  function updateYear(value: string) {
    const next = Number(value);
    if (/^\d{4}$/.test(value) && supportedYear(next)) {
      moveCursor(offsetMonth(cursor, (next - cursor.y) * 12));
    } else {
      setYear(value);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    closePicker();
    onJump(selection, time || null);
  }

  function inBackdrop(event: MouseEvent<HTMLDialogElement>) {
    return event.target === event.currentTarget;
  }

  return (
    <>
      <button
        type="button"
        className="calendar-jump__trigger"
        ref={triggerRef}
        aria-haspopup="dialog"
        aria-label="К дате и времени"
        aria-controls={`${id}-dialog`}
        aria-expanded={open}
        onClick={openPicker}
      >
        <CalendarIcon size={18} />
        <span className="calendar-action-full">К дате и времени</span>
        <span className="calendar-action-compact">Дата</span>
      </button>
      <dialog
        className="calendar-jump"
        ref={dialogRef}
        id={`${id}-dialog`}
        aria-labelledby={`${id}-title`}
        onCancel={(event) => { event.preventDefault(); closePicker(); }}
        onClose={() => setOpen(false)}
        onPointerDown={(event) => { startsOnBackdrop.current = inBackdrop(event); }}
        onClick={(event) => {
          if (startsOnBackdrop.current && inBackdrop(event)) closePicker();
          startsOnBackdrop.current = false;
        }}
      >
        <form className="calendar-jump__body" onSubmit={submit}>
          <header className="calendar-jump__header">
            <div>
              <p className="calendar-jump__eyebrow">Календарь · Москва</p>
              <h2 id={`${id}-title`}>Выберите дату</h2>
            </div>
            <button type="button" className="calendar-jump__icon" aria-label="Закрыть выбор даты" onClick={closePicker}>
              <CloseIcon size={19} />
            </button>
          </header>

          <div className="calendar-jump__navigation">
            <button
              type="button"
              className="calendar-jump__icon"
              aria-label="Предыдущий месяц"
              disabled={cursor.y === FIRST_YEAR && cursor.m === 1}
              onClick={() => moveCursor(offsetMonth(cursor, -1))}
            >
              <ChevronLeftIcon size={19} />
            </button>
            <select
              aria-label="Месяц"
              value={cursor.m}
              onChange={(event) => moveCursor(offsetMonth(cursor, Number(event.target.value) - cursor.m))}
            >
              {MONTHS.map((name, index) => <option key={name} value={index + 1}>{name}</option>)}
            </select>
            <input
              aria-label="Год"
              type="number"
              inputMode="numeric"
              min={FIRST_YEAR}
              max={LAST_YEAR}
              value={year}
              onChange={(event) => updateYear(event.target.value)}
              onBlur={() => setYear(String(cursor.y))}
              onKeyDown={(event) => {
                if (event.key !== "Enter") return;
                event.preventDefault();
                setYear(String(cursor.y));
                dialogRef.current?.querySelector<HTMLButtonElement>(`button[data-day="${cursorKey}"]`)?.focus();
              }}
            />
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
          <div className="calendar-jump__sr-only" id={`${id}-month`} aria-live="polite">
            {MONTHS[cursor.m - 1]} {cursor.y}
          </div>
          <p className="calendar-jump__sr-only" id={`${id}-keyboard`}>
            Стрелки перемещают по дням, Page Up и Page Down — по месяцам. Нажмите Enter, чтобы выбрать день.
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
              <small>Необязательно</small>
            </label>
            <input id={`${id}-time`} type="time" step={60} value={time} onChange={(event) => setTime(event.target.value)} />
            {time && <button className="calendar-jump__icon" type="button" aria-label="Убрать время" onClick={() => setTime("") }>
              <CloseIcon size={17} />
            </button>}
          </div>

          <footer className="calendar-jump__footer">
            <output aria-live="polite">{formatLongDate(selection)}{time ? ` · ${time} МСК` : ""}</output>
            <div className="calendar-jump__actions">
              <button type="button" onClick={() => { setSelection(today); moveCursor(today); }}>Сегодня</button>
              <button type="submit">Перейти</button>
            </div>
          </footer>
        </form>
      </dialog>
    </>
  );
}
