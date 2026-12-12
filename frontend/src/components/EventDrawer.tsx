import { eventText } from "../lib/eventText";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useGroups } from "../context/GroupContext";
import { useAsync } from "../hooks/useAsync";
import { eventIcsLink, eventLink, occurrenceWhenLabel } from "../lib/event";
import { isValidHttpUrl } from "../lib/date";
import { DemoBadge, CertificateBadge, EventStatusPill, ConflictBadge } from "./Badges";
import { CertificateBox } from "./CertificateBox";
import { ConflictBox } from "./ConflictBox";
import { EventFacts, EventSource } from "./EventDetails";
import { FavoriteButton } from "./FavoriteButton";
import { GroupSelect } from "./GroupSelect";
import {
  CalendarPlusIcon,
  ClockIcon,
  CloseIcon,
  ExternalLinkIcon,
  ShieldIcon,
} from "./icons";

export function EventDrawer({ eventId, occurrenceId, onClose, onNavigate = onClose }: {
  eventId: string; occurrenceId?: string; onClose: () => void; onNavigate?: () => void;
}) {
  const { group } = useGroups();
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const drawerRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  const [picked, setPicked] = useState(occurrenceId);
  const eventState = useAsync(() => api.event(eventId), [eventId]);
  const event = eventState.data?.id === eventId ? eventState.data : null;
  const occurrence = event?.occurrences.find((item) => item.id === picked) ?? event?.occurrences[0] ?? null;
  const conflictKey = `${eventId}:${group?.id}:${occurrence?.id}`;
  const conflictState = useAsync(async () => ({
    key: conflictKey, result: await api.conflicts(eventId, group!.id, occurrence?.id),
  }), [conflictKey], { enabled: Boolean(group && event) });
  const conflict = conflictState.data?.key === conflictKey ? conflictState.data.result : null;

  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const shell = document.querySelector<HTMLElement>(".app-shell");
    const page = document.getElementById("main-content");
    const priorInert = shell?.inert ?? false;
    const priorOverflow = page?.style.overflowY ?? "";
    if (shell) shell.inert = true;
    if (page) page.style.overflowY = "hidden";

    const onKeyDown = (keyboardEvent: KeyboardEvent) => {
      if (keyboardEvent.key === "Escape") {
        keyboardEvent.preventDefault();
        onCloseRef.current();
        return;
      }
      if (keyboardEvent.key !== "Tab") return;
      const drawer = drawerRef.current;
      if (!drawer) return;
      const controls = Array.from(drawer.querySelectorAll<HTMLElement>(
        'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]',
      )).filter((node) => node.getClientRects().length > 0);
      const first = controls[0];
      const last = controls[controls.length - 1];
      const active = document.activeElement;
      if (first && last && (!drawer.contains(active) || active === (keyboardEvent.shiftKey ? first : last))) {
        keyboardEvent.preventDefault();
        (keyboardEvent.shiftKey ? last : first).focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    closeRef.current?.focus({ preventScroll: true });
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      if (shell) shell.inert = priorInert;
      if (page) page.style.overflowY = priorOverflow;
      if (opener?.isConnected) opener.focus({ preventScroll: true });
    };
  }, []);

  const canDownload = event?.status === "published" && occurrence && !occurrence.time_unknown && occurrence.start_at;
  const registration = event?.status === "published" && isValidHttpUrl(event.registration_url) ? event.registration_url : null;

  return createPortal(
    <>
      <div className="drawer-overlay" onClick={onClose} aria-hidden="true" />
      <aside ref={drawerRef} className="drawer" role="dialog" aria-modal="true" aria-label="Карточка мероприятия">
        <div className="drawer-head">
          <div className="drawer-head-main">
            <h2 className="drawer-title">{event?.title ?? "Загрузка…"}</h2>
            {event ? (
              <div className="badge-row">
                <EventStatusPill status={event.status} />
                <CertificateBadge status={event.certificate.status} />
                {conflict ? <ConflictBadge conflict={conflict} /> : null}
                {event.is_demo ? <DemoBadge /> : null}
              </div>
            ) : null}
          </div>
          <button
            ref={closeRef}
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Закрыть карточку"
            title="Закрыть"
          >
            <CloseIcon size={18} />
          </button>
        </div>

        <div className="drawer-body">
          {eventState.loading ? (
            <div className="stack" aria-live="polite">
              <div className="skeleton" style={{ height: 16, width: "60%" }} />
              <div className="skeleton" style={{ height: 64 }} />
              <div className="skeleton" style={{ height: 64 }} />
            </div>
          ) : null}

          {eventState.error ? (
            <div className="alert alert-error" role="alert">
              {eventState.error.message}
              <div style={{ marginTop: 10 }}>
                <button type="button" className="btn btn-sm" onClick={eventState.reload}>
                  Повторить
                </button>
              </div>
            </div>
          ) : null}

          {event ? (
            <>
              {picked && picked !== occurrence?.id && <p className="event-status-note">
                Сеанс больше недоступен. Показаны актуальные сведения о мероприятии.
              </p>}
              {event.status === "cancelled" ? (
                <div className="event-status-note">Мероприятие отменено организатором</div>
              ) : null}
              {event.status === "postponed" ? (
                <div className="event-status-note">Мероприятие перенесено — уточните дату</div>
              ) : null}

              <p className="event-drawer-when"><ClockIcon size={16} /> {occurrenceWhenLabel(occurrence)}</p>
              <div className="drawer-actions">
                {registration && <a className="btn btn-primary" href={registration} target="_blank" rel="noopener noreferrer">
                  Зарегистрироваться <ExternalLinkIcon size={14} />
                </a>}
                <FavoriteButton eventId={event.id} className="btn btn-sm" label="В избранное" />
                {canDownload && occurrence && <a className="btn btn-sm" href={eventIcsLink(event.id, occurrence)}>
                  <CalendarPlusIcon size={16} /> В календарь (.ics)
                </a>}
              </div>
              <section>
                <h3 className="drawer-section-title">Когда и где</h3>
                <EventFacts event={event} occurrence={occurrence} onOccurrenceChange={setPicked} />
              </section>

              <section>
                <h3 className="drawer-section-title">Пересечение с парами</h3>
                {group ? <ConflictBox conflict={conflict} groupCode={group.code}
                  loading={conflictState.loading || (!conflict && !conflictState.error)} onRetry={conflictState.reload} />
                  : <div className="event-no-group">
                    <p className="muted small">Выберите группу для проверки этого сеанса.</p>
                    <GroupSelect inline />
                  </div>}
              </section>
              <section>
                <h3 className="drawer-section-title">Служебный пропуск</h3>
                <CertificateBox certificate={event.certificate} />
              </section>

              {event.summary || event.description ? (
                <section>
                  <h3 className="drawer-section-title">Описание</h3>
                  <p className="event-text">{eventText(event.description || event.summary || "")}</p>
                </section>
              ) : null}

              <section>
                <h3 className="drawer-section-title">Первоисточник</h3>
                <EventSource event={event} />
              </section>
              <Link className="drawer-link-btn" to={eventLink(event.id, occurrence?.id)} onClick={onNavigate}>
                <ShieldIcon size={16} /> Открыть полную страницу
              </Link>
            </>
          ) : null}
        </div>
      </aside>
    </>, document.body,
  );
}
