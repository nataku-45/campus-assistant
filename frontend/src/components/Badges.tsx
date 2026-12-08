import type { Conflict, EventStatus } from "../api/types";
import { certificateShortLabel, certificateTone } from "../lib/certificate";
import { conflictHeadline } from "../lib/conflict";

export function DemoBadge() {
  return <span className="badge badge-demo">демонстрационные данные</span>;
}

export function CertificateBadge({ status }: { status: "confirmed_yes" | "confirmed_no" | "unknown" }) {
  const tone = certificateTone(status);
  const className =
    tone === "yes"
      ? "badge badge-cert-yes"
      : tone === "no"
        ? "badge badge-cert-no"
        : "badge badge-cert-unknown";
  return <span className={className}>{certificateShortLabel(status)}</span>;
}

const STATUS_LABELS: Record<EventStatus, string> = {
  draft: "Черновик",
  published: "Опубликовано",
  postponed: "Перенесено",
  cancelled: "Отменено",
  archived: "В архиве",
};

export function eventStatusLabel(status: EventStatus): string {
  return STATUS_LABELS[status];
}

export function EventStatusBadge({ status }: { status: EventStatus }) {
  if (status === "published") return null;
  return <span className={`badge badge-status-${status}`}>{STATUS_LABELS[status]}</span>;
}

export function EventStatusPill({ status }: { status: EventStatus }) {
  return <span className={`badge badge-status-${status}`}>{STATUS_LABELS[status]}</span>;
}

export function ConflictBadge({ conflict }: { conflict: Conflict }) {
  if (conflict.state !== "conflict") return null;
  return <span className="badge badge-accent">{conflictHeadline(conflict)}</span>;
}
