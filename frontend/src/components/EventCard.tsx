import { eventText } from "../lib/eventText";
import { Link } from "react-router-dom";
import type { Conflict, Event } from "../api/types";
import { eventWhenLabel } from "../lib/event";
import { DemoBadge, CertificateBadge, EventStatusBadge, ConflictBadge } from "./Badges";
import { FavoriteButton } from "./FavoriteButton";
import { BuildingIcon, ClockIcon, ExternalLinkIcon, MapPinIcon } from "./icons";

export function EventCard({ event, conflict }: { event: Event; conflict?: Conflict | null }) {
  const certStatus = event.certificate.status;

  return (
    <article className={`event-card${conflict?.state === "conflict" ? " is-conflict" : ""}`}>
      <div className="event-card-head">
        <h3 className="event-card-title">
          <Link to={`/events/${event.id}`}>{event.title}</Link>
        </h3>
        <FavoriteButton eventId={event.id} />
      </div>

      {event.summary ? <p className="event-card-summary">{eventText(event.summary)}</p> : null}

      <div className="event-card-meta">
        <div className="event-card-meta-row">
          <ClockIcon size={15} />
          <span>{eventWhenLabel(event)}</span>
        </div>
        {event.location ? (
          <div className="event-card-meta-row">
            <MapPinIcon size={15} />
            <span>{event.location}</span>
          </div>
        ) : null}
        {event.organization ? (
          <div className="event-card-meta-row">
            <BuildingIcon size={15} />
            <span>
              {event.organization.name}
              {event.organization.category ? ` · ${event.organization.category}` : ""}
            </span>
          </div>
        ) : null}
      </div>

      <div className="badge-row">
        <span className="event-scope-label">{event.scope === "city" ? "Москва" : "Мосполитех"}</span>
        <CertificateBadge status={certStatus} />
        <EventStatusBadge status={event.status} />
        {conflict ? <ConflictBadge conflict={conflict} /> : null}
        {event.is_demo ? <DemoBadge /> : null}
      </div>

      <div className="event-card-foot">
        {event.source?.url ? (
          <a
            className="link-external small"
            style={{ position: "relative", zIndex: 2 }}
            href={event.source.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            Источник <ExternalLinkIcon size={12} style={{ display: "inline", verticalAlign: "-1px" }} />
          </a>
        ) : (
          <span className="dim small">Источник не указан</span>
        )}
      </div>
    </article>
  );
}
