import { eventText } from "../lib/eventText";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { CertificateBadge, ConflictBadge, DemoBadge, EventStatusPill } from "../components/Badges";
import { CertificateBox } from "../components/CertificateBox";
import { ConflictBox } from "../components/ConflictBox";
import { EventFacts, EventSource } from "../components/EventDetails";
import { FavoriteButton } from "../components/FavoriteButton";
import { GroupSelect } from "../components/GroupSelect";
import { ArrowLeftIcon, CalendarPlusIcon, ClockIcon, ExternalLinkIcon, MapPinIcon, ShieldIcon } from "../components/icons";
import { ErrorState } from "../components/PageState";
import { useGroups } from "../context/GroupContext";
import { useAsync } from "../hooks/useAsync";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { isValidHttpUrl } from "../lib/date";
import { eventIcsLink, occurrenceWhenLabel } from "../lib/event";

export function EventPage() {
  const { id = "" } = useParams<{ id: string }>();
  const [params, setParams] = useSearchParams();
  const { group } = useGroups();
  const eventState = useAsync(() => api.event(id), [id]);
  const event = eventState.data?.id === id ? eventState.data : null;
  const preferred = params.get("session");
  const occurrence = event?.occurrences.find((item) => item.id === preferred) ?? event?.occurrences[0] ?? null;
  const conflictKey = `${id}:${group?.id}:${occurrence?.id}`;
  const conflictState = useAsync(async () => ({
    key: conflictKey, result: await api.conflicts(id, group!.id, occurrence?.id),
  }), [conflictKey], { enabled: Boolean(group && event) });
  const conflict = conflictState.data?.key === conflictKey ? conflictState.data.result : null;
  const adminState = useAsync(() => api.admin.me(), []);
  useDocumentTitle(event?.title ?? "Мероприятие");

  if (eventState.error) {
    const notFound = eventState.error.status === 404;
    return <div className="stack">
      <Link to="/catalog" className="btn btn-ghost btn-sm"><ArrowLeftIcon size={15} /> К афише</Link>
      <ErrorState title={notFound ? "Мероприятие не найдено" : "Не удалось открыть мероприятие"}
        message={notFound ? "Возможно, событие сняли с публикации или ссылка устарела." : eventState.error.message}
        onRetry={eventState.reload} />
    </div>;
  }
  if (!event) return <div className="stack" role="status" aria-label="Загружаем мероприятие">
    <div className="skeleton" style={{ height: 180, borderRadius: 20 }} />
    <div className="skeleton" style={{ height: 120, borderRadius: 20 }} />
  </div>;

  const published = event.status === "published";
  const registration = published && isValidHttpUrl(event.registration_url) ? event.registration_url : null;
  const calendar = published && occurrence && !occurrence.time_unknown && occurrence.start_at
    ? eventIcsLink(event.id, occurrence) : null;
  const source = isValidHttpUrl(event.source?.url ?? null) ? event.source?.url : null;
  const chooseOccurrence = (occurrenceId: string) => {
    const next = new URLSearchParams(params);
    next.set("session", occurrenceId);
    setParams(next, { replace: true });
  };

  return <>
    <nav className="breadcrumbs" aria-label="Путь к мероприятию">
      <Link to="/calendar">Календарь</Link><span aria-hidden="true">/</span>
      <Link to={event.scope === "city" ? "/catalog?scope=city" : "/catalog"}>Афиша</Link>
    </nav>
    <header className="event-hero event-detail-hero">
      <div className="badge-row">
        <span className="event-scope-label">{event.scope === "city" ? "Москва" : "Мосполитех"}</span>
        <EventStatusPill status={event.status} />
        <CertificateBadge status={event.certificate.status} />
        {conflict && <ConflictBadge conflict={conflict} />}
        {event.is_demo && <DemoBadge />}
      </div>
      <h1>{event.title}</h1>
      <div className="event-quick-info">
        <span><ClockIcon size={17} />{occurrenceWhenLabel(occurrence)}</span>
        {event.location && <span><MapPinIcon size={17} />{event.location}</span>}
      </div>
      {!published && <p className="event-status-note">{event.status === "cancelled"
        ? "Мероприятие отменено организатором." : "Мероприятие перенесено — уточните новую дату."}</p>}
      {preferred && preferred !== occurrence?.id && <p className="event-status-note">
        Сеанс по этой ссылке больше недоступен. Показаны актуальные сведения о мероприятии.
      </p>}
      <div className="event-actions">
        {registration ? <a className="btn btn-primary" href={registration} target="_blank" rel="noopener noreferrer">
          Зарегистрироваться <ExternalLinkIcon size={15} />
        </a> : published && source ? <a className="btn btn-primary" href={source} target="_blank" rel="noopener noreferrer">
          Условия участия <ExternalLinkIcon size={15} />
        </a> : null}
        <FavoriteButton eventId={event.id} className="btn" label="В избранное" />
        {calendar && <a className="btn" href={calendar}><CalendarPlusIcon size={16} /> В календарь (.ics)</a>}
      </div>
    </header>

    <div className="event-detail-grid">
      <section className="event-section event-detail-facts">
        <h2>Когда и где</h2>
        <EventFacts event={event} occurrence={occurrence} onOccurrenceChange={chooseOccurrence} />
      </section>
      <section className="event-section event-detail-conflict">
        <h2>Совместимость с расписанием</h2>
        {group ? <ConflictBox conflict={conflict} groupCode={group.code}
          loading={conflictState.loading || (!conflict && !conflictState.error)} onRetry={conflictState.reload} />
          : <div className="event-no-group">
            <p className="muted small">Выберите учебную группу, чтобы проверить этот сеанс на пересечения с парами.</p>
            <GroupSelect inline />
          </div>}
      </section>
      <section className="event-section event-detail-description">
        <h2>О мероприятии</h2>
        <p className="event-text">{eventText(event.description || event.summary || "Описание не опубликовано.")}</p>
      </section>
      <section className="event-section event-detail-certificate">
        <h2>Служебный пропуск</h2>
        <CertificateBox certificate={event.certificate} />
      </section>
      <section className="event-section event-detail-source">
        <h2>Первоисточник</h2>
        <EventSource event={event} />
        {adminState.data && <Link className="btn btn-sm" to={`/admin/events/${event.id}`}>
          <ShieldIcon size={15} /> Открыть в редакторе
        </Link>}
      </section>
    </div>
  </>;
}
