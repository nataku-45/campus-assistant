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
import { SelectMenu } from "./SelectMenu";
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
  const [mode, setMode] = useState<"plan" | "chat">("plan");
  const [chatLog, setChatLog] = useState<Array<{ role: "user" | "assistant"; content: string }>>([]);
  const [chatText, setChatText] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState("");
  const [remaining, setRemaining] = useState<number | null>(null);
  const chatEnd = useRef<HTMLDivElement>(null);
  const selectedDay = dayKey(calendarDay);

  useEffect(() => {
    chatEnd.current?.scrollIntoView({ block: "end" });
  }, [chatLog, chatLoading]);

  async function sendChat(form: FormEvent) {
    form.preventDefault();
    const message = chatText.trim();
    if (!message || chatLoading) return;
    const history = chatLog.slice(-8);
    setChatLog((log) => [...log, { role: "user", content: message }]);
    setChatText("");
    setChatError("");
    setChatLoading(true);
    try {
      const data = await api.chat(message, history);
      setChatLog((log) => [...log, { role: "assistant", content: data.reply }]);
      setRemaining(data.remaining);
    } catch (exception) {
      setChatError(exception instanceof Error ? exception.message : "Чат недоступен.");
    } finally {
      setChatLoading(false);
    }
  }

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
      <header><h2 id="planner-launcher-title">{mode === "plan" ? "Подбор без накладок" : "Чат с ИИ"}</h2><button className="btn" aria-label="Закрыть планировщик" onClick={() => dialog.current?.close()}><CloseIcon size={18} /></button></header>
      <div className="planner-tabs" role="tablist" aria-label="Режим">
        <button type="button" role="tab" aria-selected={mode === "plan"} onClick={() => setMode("plan")}>Подбор</button>
        <button type="button" role="tab" aria-selected={mode === "chat"} onClick={() => setMode("chat")}>Чат с ИИ</button>
      </div>
      {mode === "plan" ? <>
      {group ? <p className="planner-context">Группа {group.code} · {formatDayMonth(calendarDay)} выбрано в календаре</p>
        : <div className="planner-notice"><p>Выберите учебную группу, чтобы проверить пересечения с парами.</p><GroupSelect inline /></div>}
      <form onSubmit={handleSubmit}>
        <label className="planner-field">Тема (необязательно)
          <input maxLength={240} value={text} onChange={(input) => setText(input.target.value)} placeholder="Например, выставки или театр" />
        </label>
        <div className="planner-filters">
          <label className="planner-field">Даты
            <SelectMenu ariaLabel="Даты" value={period} onChange={(value) => setPeriod(value as ChatPeriod)}
              options={[{ value: "calendar", label: "Выбранная неделя" }, { value: "selected_day", label: "Выбранный день" },
                { value: "today", label: "Сегодня" }, { value: "tomorrow", label: "Завтра" }, { value: "next_week", label: "Следующая неделя" }]} />
          </label>
          <label className="planner-field">Афиша
            <SelectMenu ariaLabel="Афиша" value={scope ?? defaultScope} onChange={(value) => setScope(value as PlannerScope)}
              options={[{ value: "campus", label: "Мосполитех" }, { value: "city", label: "Москва" }, { value: "all", label: "Все события" }]} />
          </label>
          <label className="planner-field">Предпочтительно
            <SelectMenu ariaLabel="Предпочтительно" value={timing} onChange={(value) => setTiming(value as PlannerTiming)}
              options={[{ value: "any", label: "В любое время" }, { value: "after_classes", label: "После пар" },
                { value: "window", label: "Между парами" }, { value: "free_day", label: "В день без пар" }]} />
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
          {entry.estimated_end ? <p className="dim small">Время окончания не указано — проверка по оценке длительности.</p> : null}
          {entry.event.location && <p>{entry.event.location}</p>}
          <p className="planner-reason">{entry.reason}</p>
        </li>)}</ul>
      </div>}
      </> : (
        <div className="planner-chat">
          <div className="planner-chat-log" aria-live="polite">
            {!chatLog.length && (
              <p className="planner-chat-hint">Спросите про пары, события, сообщества, карту или пропуск. Я подскажу, где это найти.</p>
            )}
            {chatLog.map((item, index) => (
              <div key={index} className={`planner-msg is-${item.role}`}>{item.content}</div>
            ))}
            {chatLoading && <div className="planner-msg is-assistant is-typing">Думаю…</div>}
            <div ref={chatEnd} />
          </div>
          {chatError && <p className="planner-notice planner-error" role="alert">{chatError}</p>}
          <form className="planner-chat-form" onSubmit={sendChat}>
            <input value={chatText} maxLength={1200} placeholder="Например: где посмотреть пары на завтра?"
              aria-label="Сообщение для ИИ" onChange={(input) => setChatText(input.target.value)} />
            <button className="btn btn-primary" disabled={chatLoading || !chatText.trim()}>Отправить</button>
          </form>
          <p className="planner-chat-limit">
            {remaining === null ? "10 сообщений в день" : `Осталось сегодня: ${remaining} из 10`}
          </p>
        </div>
      )}
    </dialog>
    {event && <EventDrawer eventId={event.event.id} occurrenceId={event.occurrence.id}
      onClose={() => { setEvent(null); requestAnimationFrame(() => dialog.current?.showModal()); }}
      onNavigate={() => setEvent(null)} />}
  </>;
}
