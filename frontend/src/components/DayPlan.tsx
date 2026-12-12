import { useState } from "react";
import { api } from "../api/client";
import { useAsync } from "../hooks/useAsync";
import { buildDay, checkSlot, readSelection, savedSessions } from "../lib/dayPlan";
import type { DayEvent, PlanItem } from "../lib/dayPlan";
import { formatTimeRange } from "../lib/date";
import "../styles/day-plan.css";

function slotTime(row: PlanItem) {
  if (!Number.isFinite(row.start) || !Number.isFinite(row.end)) return "Время уточняется";
  return formatTimeRange(new Date(row.start).toISOString(), new Date(row.end).toISOString());
}

export function DayPlan({ groupId, date, details }: {
  groupId: string; date: string; details: (entry: DayEvent) => void;
}) {
  const key = "ca.plan." + groupId + "." + date;
  const [picked, setPicked] = useState(() => readSelection(key));
  const [message, setMessage] = useState("");
  const {data, loading, error, reload} = useAsync(async () => {
    const schedule = await api.schedule(groupId, date, date);
    if (schedule.state !== "ready") return { schedule, plan: null };
    const plan = await api.recommend({ group_id: groupId, from: date, to: date, scope: "all",
      timing: "any", query: "", use_ai: false, limit: 20 }, new AbortController().signal);
    const absent = new Set(picked.filter(id => !plan.recommendations.some(row => row.occurrence.id === id)));
    const restored = absent.size ? savedSessions(await api.events({from: date, to: date}), absent, date) : [];
    for (const row of restored) {
      if (!row.estimated_end) continue;
      const check = await api.conflicts(row.event.id, groupId, row.occurrence.id);
      row.assumed_duration_minutes = check.assumed_duration_minutes;
    }
    return { schedule, plan, restored };
  }, [groupId, date]);

  function save(ids: string[], status: string) {
    setPicked(ids);
    try {
      if (ids.length) localStorage.setItem(key, JSON.stringify(ids));
      else localStorage.removeItem(key);
      setMessage(status);
    } catch { setMessage("Изменения видны только до закрытия плана. Хранилище браузера недоступно."); }
  }
  if (loading) return <p role="status">Сверяем пары и афишу…</p>;
  if (!data || error || data.plan?.schedule_state !== "ready") return <div className="planner-notice">
    <p role="alert">{error?.message ?? "Для этой даты нет актуального расписания. Выберите другой день или обновите данные."}</p>
    <button className="btn" onClick={reload}>Обновить</button>
  </div>;
  const { rows, available, missing } = buildDay(data.schedule.classes, data.plan.recommendations, picked, data.restored);
  function label(item: PlanItem) {
    const event = item.event;
    return <div className="day-plan-info">
      {event ? <button className="day-plan-title" onClick={() => details(event)}>{item.title}</button>
        : <strong>{item.title}</strong>}
      <small>{item.place || (event ? "Место уточняется" : "Аудитория не указана")}</small>
      {event?.estimated_end && <small>Окончание по оценке · {event.assumed_duration_minutes} мин</small>}
    </div>;
  }
  return <section className="day-plan" aria-label="Расписание дня">
    <p className="day-plan-meta">Пар: {data.schedule.classes.length} · Событий: {rows.length - data.schedule.classes.length} · МСК</p>
    {rows.length ? <ol>{rows.map((item, index) => {
      const previous = rows[index - 1];
      const gap = previous && Math.floor((item.start - previous.end) / 60000);
      return <li key={(item.event ? "event-" : "class-") + item.id}>
        {previous && gap >= 0 && <small className={gap < 20 ? "day-plan-tight" : ""}>
          {gap < 20 ? "Мало времени на переход" : "Перерыв"} · {gap} мин{previous.event?.estimated_end ? " по оценке" : ""}
        </small>}
        <div className="day-plan-row">
          <div className="day-plan-time">{slotTime(item)}<small>{item.event ? "Событие" : "Пара"}</small></div>
          {label(item)}
          {item.event && <button className="btn" aria-label={"Убрать из плана " + item.title}
            onClick={() => save(picked.filter(id => id !== item.id), "Событие убрано из плана.")}>Убрать</button>}
        </div>
      </li>;
    })}</ol> : <p>Пар нет. Можно выбрать событие из афиши.</p>}
    {missing.length > 0 && <div className="planner-notice">
      <p>Вне текущей подборки или пересекаются по времени: {missing.length}. Эти события не включены в план.</p>
      <button className="btn" onClick={() => save(picked.filter(id => !missing.includes(id)), "Выбор обновлён.")}>Убрать недоступные</button>
    </div>}
    <p className="day-plan-meta" role="status">{message || "Выбор сохраняется на этом устройстве. Время в пути проверьте отдельно."}</p>
    <h3>Добавить в план</h3>
    {!available.length && <p>{picked.length ? "Других вариантов в подборке нет." : data.plan.message}</p>}
    {available.map(item => {
      const blocked = checkSlot(item, rows);
      return <div key={item.id} className="day-plan-choice">
        <div className="day-plan-row">
          <div className="day-plan-time">{slotTime(item)}</div>
          {label(item)}
          <button className="btn" disabled={!!blocked} aria-label={"Добавить в план " + item.title}
            onClick={() => save([...picked, item.id], "Событие добавлено. План сохранён на устройстве.")}>Добавить</button>
        </div>
        <small>{blocked || item.event?.reason}</small>
      </div>;
    })}
  </section>;
}
