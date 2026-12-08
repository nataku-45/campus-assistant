import { Link } from "react-router-dom";
import type { Event, Occurrence } from "../api/types";
import { formatDateTime, isValidHttpUrl, pluralMinutes } from "../lib/date";
import { occurrenceWhenLabel } from "../lib/event";
import { ExternalLinkIcon, MapPinIcon } from "./icons";

export function EventFacts({ event, occurrence, onOccurrenceChange }: {
  event: Event; occurrence: Occurrence | null; onOccurrenceChange: (id: string) => void;
}) {
  const timed = occurrence && !occurrence.all_day && !occurrence.time_unknown && occurrence.start_at;
  const duration = timed && occurrence.end_at
    ? Math.round((Date.parse(occurrence.end_at) - Date.parse(timed)) / 60_000) : 0;
  const room = event.scope === "campus"
    ? event.location?.match(/(?:^\s*|(?:аудитория|ауд\.)\s*)([A-ZА-ЯЁ]{1,3}[-‑]?\d{2,4})\b/i)?.[1] : undefined;
  return <>
    {event.occurrences.length > 1 && <label className="event-session-picker">Сеанс
      <select className="select" value={occurrence?.id ?? ""} onChange={(change) => onOccurrenceChange(change.target.value)}>
        {event.occurrences.map((item, index) => <option key={item.id} value={item.id}>
          {index + 1}. {occurrenceWhenLabel(item)}
        </option>)}
      </select>
    </label>}
    <dl className="meta-list event-facts">
      {timed ? <>
        <div className="meta-item"><dt>Начало</dt><dd>{formatDateTime(timed)} · МСК</dd></div>
        <div className="meta-item"><dt>Окончание</dt><dd>{occurrence.end_at ? formatDateTime(occurrence.end_at) : "Не указано"}</dd></div>
        {duration > 0 && <div className="meta-item"><dt>Длительность</dt><dd>{duration} {pluralMinutes(duration)}</dd></div>}
      </> : <div className="meta-item"><dt>Когда</dt><dd>{occurrenceWhenLabel(occurrence)}</dd></div>}
      <div className="meta-item"><dt>Место</dt><dd>{event.location ?? "Не указано"}</dd></div>
      {event.format && <div className="meta-item"><dt>Формат</dt><dd>{event.format}</dd></div>}
      {event.organization && <div className="meta-item">
        <dt>{event.source?.kind.startsWith("agenda_") ? "Афиша" : "Организатор"}</dt><dd>{event.organization.name}</dd>
      </div>}
      {event.organization?.category && <div className="meta-item"><dt>Категория</dt><dd>{event.organization.category}</dd></div>}
    </dl>
    {room ? <Link className="btn btn-sm" to={`/buildings?view=search&q=${encodeURIComponent(room)}`}>
      <MapPinIcon size={15} /> Найти аудиторию
    </Link> : event.scope === "city" && event.location ? <a className="btn btn-sm"
      href={`https://yandex.ru/maps/?text=${encodeURIComponent(event.location)}`} target="_blank" rel="noopener noreferrer">
      <MapPinIcon size={15} /> Найти место на карте
    </a> : null}
  </>;
}

export function EventSource({ event }: { event: Event }) {
  const source = event.source;
  const url = isValidHttpUrl(source?.url ?? null) ? source?.url : null;
  return <>
    {url ? <a className="btn btn-sm event-source-link" href={url} target="_blank" rel="noopener noreferrer">
      Открыть первоисточник <ExternalLinkIcon size={14} /> <small>{new URL(url).hostname}</small>
    </a> : <p className="muted small">Ссылка на первоисточник не указана.</p>}
    {(source?.published_at || source?.retrieved_at || event.updated_at) && <dl className="meta-list event-source-dates">
      {source?.published_at && <div className="meta-item"><dt>Опубликовано в источнике</dt><dd>{formatDateTime(source.published_at)}</dd></div>}
      {source?.retrieved_at && <div className="meta-item"><dt>Данные получены</dt><dd>{formatDateTime(source.retrieved_at)}</dd></div>}
      {event.updated_at && <div className="meta-item"><dt>Карточка обновлена</dt><dd>{formatDateTime(event.updated_at)}</dd></div>}
    </dl>}
  </>;
}
