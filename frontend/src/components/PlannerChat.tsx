import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api/client";
import type { PlannerResult, PlannerScope, PlannerTiming, Recommendation } from "../api/planner";
import { useGroups } from "../context/GroupContext";
import { dayAdd, dayKey, formatDateTime, formatDayMonth, mondayOf, todayInMoscow } from "../lib/date";
import type { Day } from "../lib/date";
import { parsePlannerMessage } from "../lib/planner-chat";
import type { ChatPeriod } from "../lib/planner-chat";
import { EventDrawer } from "./EventDrawer";
import { GroupSelect } from "./GroupSelect";
import { CloseIcon } from "./icons";
import { occurrenceWhenLabel } from "../lib/event";
import "../styles/schedule-planner.css";
import "../styles/planner-launcher.css";

function plannerRange(period: ChatPeriod, selected: Day) {
  const today = todayInMoscow();
  if (period === "today" || period === "tomorrow" || period === "selected_day") {
    const day = period === "selected_day" ? selected : period === "today" ? today : dayAdd(today, 1);
    return [day, day];
  }
  const from = period === "next_week" ? dayAdd(mondayOf(today), 7) : mondayOf(selected);
  return [from, dayAdd(from, 6)];
}

export function PlannerChat({ calendarDay, defaultScope }: { calendarDay: Day; defaultScope: PlannerScope }) {
  const { groupId, group } = useGroups();
  const dialog = useRef<HTMLDialogElement>(null);
  const request = useRef<AbortController | null>(null);
  const [text, setText] = useState("");
  const [previousTopic, setPreviousTopic] = useState("");
  const [useAI, setUseAI] = useState(false);
  const [scope, setScope] = useState<PlannerScope | null>(null);
  const [period, setPeriod] = useState<ChatPeriod>("calendar");
  const [timing, setTiming] = useState<PlannerTiming>("any");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<PlannerResult | null>(null);
  const [hasTopic, setHasTopic] = useState(false);
  const [event, setEvent] = useState<Recommendation | null>(null);
  const selectedDay = dayKey(calendarDay);

  useEffect(() => {
    request.current?.abort();
    setResult(null);
    setError("");
    setLoading(false);
    return () => request.current?.abort();
  }, [groupId, selectedDay, scope, defaultScope, period, timing]);

  async function submit(value: string) {
    if (!groupId || loading) return;
    const message = parsePlannerMessage(value, { timing, scope: scope ?? defaultScope, period }, previousTopic);
    const [from, to] = plannerRange(message.period, calendarDay);
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setHasTopic(Boolean(message.query));
    setPreviousTopic(message.query);
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const data = await api.recommend({
        group_id: groupId, from: dayKey(from), to: dayKey(to), timing: message.timing, scope: message.scope,
        query: message.query.slice(0, 240), use_ai: useAI && Boolean(message.query), limit: 6,
      }, controller.signal);
      if (!controller.signal.aborted) setResult(data);
    } catch (exception) {
      if (!controller.signal.aborted) setError(exception instanceof Error ? exception.message : "Планировщик недоступен.");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  function handleSubmit(form: FormEvent) {
    form.preventDefault();
    void submit(text);
  }

  return <>
    <button type="button" className="btn planner-launcher" aria-label="Подобрать событие" onClick={() => dialog.current?.showModal()}>
      <span aria-hidden="true">✦</span>
      <span className="calendar-action-full">Подобрать событие</span>
      <span className="calendar-action-compact">Подбор</span>
    </button>
    <dialog ref={dialog} className="planner-launcher-dialog" aria-labelledby="planner-launcher-title">
      <header><h2 id="planner-launcher-title">Подбор без накладок</h2><button className="btn" aria-label="Закрыть планировщик" onClick={() => dialog.current?.close()}><CloseIcon size={18} /></button></header>
      {group ? <p className="planner-context">Группа {group.code} · {formatDayMonth(calendarDay)} выбрано в календаре</p>
        : <div className="planner-notice"><p>Выберите учебную группу, чтобы проверить пересечения с парами.</p><GroupSelect inline /></div>}
      <form onSubmit={handleSubmit}>
        <label className="planner-field">Тема (необязательно)
          <input maxLength={240} value={text} onChange={(input) => setText(input.target.value)} placeholder="Например, выставки или театр" />
        </label>
        <div className="planner-filters">
          <label className="planner-field">Даты
            <select className="select" value={period} onChange={(input) => setPeriod(input.target.value as ChatPeriod)}>
              <option value="calendar">Выбранная неделя</option><option value="selected_day">Выбранный день</option>
              <option value="today">Сегодня</option><option value="tomorrow">Завтра</option>
              <option value="next_week">Следующая неделя</option>
            </select>
          </label>
          <label className="planner-field">Афиша
            <select className="select" value={scope ?? defaultScope} onChange={(input) => setScope(input.target.value as PlannerScope)}>
              <option value="campus">Мосполитех</option><option value="city">Москва</option><option value="all">Все события</option>
            </select>
          </label>
          <label className="planner-field">Предпочтительно
            <select className="select" value={timing} onChange={(input) => setTiming(input.target.value as PlannerTiming)}>
              <option value="any">В любое время</option><option value="after_classes">После пар</option>
              <option value="window">Между парами</option><option value="free_day">В день без пар</option>
            </select>
          </label>
        </div>
        <label className="planner-consent"><input type="checkbox" checked={useAI} onChange={(input) => setUseAI(input.target.checked)} />
          <span>Искать по смыслу с ИИ<small>Модели передаются тема и публичные описания событий, но не группа и не расписание.</small></span>
        </label>
        <button className="btn btn-primary" disabled={!groupId || loading}>{loading ? "Подбираем…" : "Подобрать мероприятия"}</button>
      </form>
      {error && <p className="planner-notice planner-error" role="alert">{error}</p>}
      {result && <div aria-live="polite">
        <p className="planner-result-note">{result.message}</p>
        {result.schedule_synced_at && <p className="planner-context">Расписание сверено: {formatDateTime(result.schedule_synced_at)}</p>}
        {result.ai_state === "fallback" && <p className="planner-mode">Поиск по смыслу недоступен, выполнен поиск по словам.</p>}
        {hasTopic && result.schedule_state === "ready" && !result.recommendations.length && <button className="btn planner-empty-action" onClick={() => { setText(""); void submit(""); }}>Подобрать без темы</button>}
        <ul className="planner-results">{result.recommendations.map((entry) => <li className="planner-card" key={`${entry.event.id}-${entry.occurrence.start_at}`}>
          <button className="planner-card-title" onClick={() => { dialog.current?.close(); setEvent(entry); }}>{entry.event.title}</button>
          <p>{occurrenceWhenLabel(entry.occurrence)} · {entry.event.scope === "city" ? "Москва" : "Мосполитех"}</p>
          {entry.event.location && <p>{entry.event.location}</p>}
          <p className="planner-reason">{entry.reason}</p>
        </li>)}</ul>
      </div>}
    </dialog>
    {event && <EventDrawer eventId={event.event.id} occurrenceId={event.occurrence.id}
      onClose={() => { setEvent(null); requestAnimationFrame(() => dialog.current?.showModal()); }}
      onNavigate={() => setEvent(null)} />}
  </>;
}
