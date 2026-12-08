import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError } from "../../api/client";
import type {
  CertificateStatus,
  Event,
  EventPatchPayload,
  EventStatus,
} from "../../api/types";
import { CertificateBadge, DemoBadge, EventStatusPill } from "../../components/Badges";
import { CertificateBox } from "../../components/CertificateBox";
import { useAsync } from "../../hooks/useAsync";
import { useDocumentTitle } from "../../hooks/useDocumentTitle";
import { certificateAdminLabel, certificateVerifiedText } from "../../lib/certificate";
import { formatDateTime, isoToDateTimeLocal, dateTimeLocalToIso } from "../../lib/date";
import { CERTIFICATE_STATUS_OPTIONS } from "../../lib/draft";
import { isTimeUnknown } from "../../lib/event";
import { AdminBackLink, Alerts, Toast } from "./AdminShared";

const EVENT_STATUS_OPTIONS: Array<{ value: EventStatus; label: string }> = [
  { value: "published", label: "Опубликовано" },
  { value: "postponed", label: "Перенесено" },
  { value: "cancelled", label: "Отменено" },
  { value: "draft", label: "Черновик (не показывается публично)" },
  { value: "archived", label: "В архиве (не показывается публично)" },
];

export function AdminEventPage() {
  const { id = "" } = useParams<{ id: string }>();
  useDocumentTitle("Карточка мероприятия");
  const state = useAsync(() => api.admin.event(id), [id]);

  if (state.loading) {
    return (
      <div className="stack" aria-live="polite">
        <div className="skeleton" style={{ height: 26, width: 260 }} />
        <div className="skeleton" style={{ height: 320, borderRadius: 20 }} />
      </div>
    );
  }

  if (state.error || !state.data) {
    return (
      <div className="stack">
        <AdminBackLink to="/admin" label="К панели" />
        <div className="page-state page-state-error" role="alert">
          <h2>Мероприятие недоступно</h2>
          <p>{state.error?.message ?? "Мероприятие не найдено"}</p>
          <button type="button" className="btn btn-primary" onClick={state.reload}>
            Повторить
          </button>
        </div>
      </div>
    );
  }

  return <EventEditor key={state.data.id} initial={state.data} />;
}

function EventEditor({ initial }: { initial: Event }) {
  const occurrence = initial.occurrences[0] ?? null;
  const [event, setEvent] = useState<Event>(initial);
  const [status, setStatus] = useState<EventStatus>(initial.status);
  const [startLocal, setStartLocal] = useState(isoToDateTimeLocal(occurrence?.start_at ?? null));
  const [endLocal, setEndLocal] = useState(isoToDateTimeLocal(occurrence?.end_at ?? null));
  const [timeUnknown, setTimeUnknown] = useState(isTimeUnknown(initial));
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<ApiError | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const [certStatus, setCertStatus] = useState<CertificateStatus>(
    initial.certificate.status,
  );
  const [eligibility, setEligibility] = useState(initial.certificate.eligibility ?? "");
  const [issuer, setIssuer] = useState(initial.certificate.issuer ?? "");
  const [evidenceSourceId, setEvidenceSourceId] = useState("");
  const [certNote, setCertNote] = useState(initial.certificate.note ?? "");
  const [certSaving, setCertSaving] = useState(false);
  const [certError, setCertError] = useState<ApiError | null>(null);
  const [certToast, setCertToast] = useState<string | null>(null);

  const applyEvent = (updated: Event) => {
    setEvent(updated);
    setStatus(updated.status);
    const nextOccurrence = updated.occurrences[0] ?? null;
    setStartLocal(isoToDateTimeLocal(nextOccurrence?.start_at ?? null));
    setEndLocal(isoToDateTimeLocal(nextOccurrence?.end_at ?? null));
    setTimeUnknown(isTimeUnknown(updated));
    setCertStatus(updated.certificate.status);
    setEligibility(updated.certificate.eligibility ?? "");
    setIssuer(updated.certificate.issuer ?? "");
    setCertNote(updated.certificate.note ?? "");
  };

  const saveEvent = async () => {
    setSaving(true);
    setFormError(null);
    setToast(null);
    const payload: EventPatchPayload = { status, time_unknown: timeUnknown };
    if (!timeUnknown) {
      const startIso = dateTimeLocalToIso(startLocal);
      const endIso = dateTimeLocalToIso(endLocal);
      if (startIso) payload.start_at = startIso;
      if (endIso) payload.end_at = endIso;
    }
    try {
      const updated = await api.admin.patchEvent(event.id, payload);
      applyEvent(updated);
      setToast("Карточка мероприятия сохранена.");
    } catch (error) {
      setFormError(
        error instanceof ApiError ? error : new ApiError(0, "Не удалось сохранить мероприятие"),
      );
    } finally {
      setSaving(false);
    }
  };

  const saveCertificate = async () => {
    setCertSaving(true);
    setCertError(null);
    setCertToast(null);
    try {
      const updated = await api.admin.updateCertificate(event.id, {
        status: certStatus,
        eligibility: eligibility.trim() || null,
        issuer: issuer.trim() || null,
        evidence_source_id: evidenceSourceId.trim() || null,
        note: certNote.trim() || null,
      });
      applyEvent(updated);
      setCertToast("Статус справки обновлён.");
    } catch (error) {
      setCertError(
        error instanceof ApiError ? error : new ApiError(0, "Не удалось обновить справку"),
      );
    } finally {
      setCertSaving(false);
    }
  };

  return (
    <>
      <div className="page-header">
        <div className="page-title-block">
          <AdminBackLink to="/admin" label="К панели" />
          <span className="page-eyebrow">Карточка мероприятия</span>
          <h1>{event.title}</h1>
          <div className="badge-row">
            <EventStatusPill status={event.status} />
            <CertificateBadge status={event.certificate.status} />
            {event.is_demo ? <DemoBadge /> : null}
          </div>
          <div className="review-meta">
            <span>
              <strong>Id:</strong> <span className="mono">{event.id}</span>
            </span>
            <span>обновлено {event.updated_at ? formatDateTime(event.updated_at) : "—"}</span>
            <span>
              <Link className="link-external" to={`/events/${event.id}`}>
                Публичная страница
              </Link>
            </span>
          </div>
        </div>
      </div>

      <div className="editor-grid">
        <section className="admin-panel">
          <div className="admin-panel-head">
            <h2>Статус и время</h2>
          </div>
          <div className="admin-panel-body">
            <Alerts error={formError} />
            {toast ? <Toast message={toast} onClose={() => setToast(null)} /> : null}

            <div className="editor-form">
              <div className="field">
                <label className="field-label" htmlFor="event-status">
                  Статус мероприятия
                </label>
                <select
                  id="event-status"
                  className="select"
                  value={status}
                  onChange={(selectEvent) => setStatus(selectEvent.target.value as EventStatus)}
                >
                  {EVENT_STATUS_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-grid">
                <div className="field">
                  <label className="field-label" htmlFor="event-start">
                    Начало (МСК)
                  </label>
                  <input
                    id="event-start"
                    className="input"
                    type="datetime-local"
                    value={startLocal}
                    disabled={timeUnknown || saving}
                    onChange={(inputEvent) => setStartLocal(inputEvent.target.value)}
                  />
                </div>
                <div className="field">
                  <label className="field-label" htmlFor="event-end">
                    Окончание (МСК)
                  </label>
                  <input
                    id="event-end"
                    className="input"
                    type="datetime-local"
                    value={endLocal}
                    disabled={timeUnknown || saving}
                    onChange={(inputEvent) => setEndLocal(inputEvent.target.value)}
                  />
                </div>
              </div>

              <label className="checkbox-row" htmlFor="event-time-unknown">
                <input
                  id="event-time-unknown"
                  type="checkbox"
                  checked={timeUnknown}
                  onChange={(checkEvent) => setTimeUnknown(checkEvent.target.checked)}
                />
                Время неизвестно (уточняется)
              </label>
              <p className="field-hint">
                Если отмечено, мероприятие не попадает в сетку календаря и не получает .ics.
                Перенос даты сбрасывает подтверждение справки.
              </p>

              <div className="review-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => void saveEvent()}
                  disabled={saving}
                >
                  {saving ? "Сохраняем…" : "Сохранить"}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    const next = initial.occurrences[0] ?? null;
                    setStartLocal(isoToDateTimeLocal(next?.start_at ?? null));
                    setEndLocal(isoToDateTimeLocal(next?.end_at ?? null));
                    setTimeUnknown(isTimeUnknown(initial));
                    setStatus(initial.status);
                  }}
                  disabled={saving}
                >
                  Вернуть исходные
                </button>
              </div>

              <dl className="meta-list">
                <div className="meta-item">
                  <dt>Текущее начало</dt>
                  <dd>{formatDateTime(occurrence?.start_at ?? null) || "время неизвестно"}</dd>
                </div>
                <div className="meta-item">
                  <dt>Текущее окончание</dt>
                  <dd>{formatDateTime(occurrence?.end_at ?? null) || "—"}</dd>
                </div>
                <div className="meta-item">
                  <dt>Время уточняется</dt>
                  <dd>{isTimeUnknown(event) ? "да" : "нет"}</dd>
                </div>
              </dl>
            </div>
          </div>
        </section>

        <section className="admin-panel">
          <div className="admin-panel-head">
            <h2>Справка о посещении</h2>
            <span className="badge">{certificateAdminLabel(event.certificate.status)}</span>
          </div>
          <div className="admin-panel-body">
            <CertificateBox certificate={event.certificate} />
            <p className="review-meta">
              <span>{certificateVerifiedText(event.certificate.verified_at)}</span>
            </p>
            <Alerts error={certError} />
            {certToast ? <Toast message={certToast} onClose={() => setCertToast(null)} /> : null}

            <div className="editor-form">
              <div className="field">
                <label className="field-label" htmlFor="cert-status">
                  Статус справки
                </label>
                <select
                  id="cert-status"
                  className="select"
                  value={certStatus}
                  onChange={(selectEvent) =>
                    setCertStatus(selectEvent.target.value as CertificateStatus)
                  }
                >
                  {CERTIFICATE_STATUS_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="field">
                <label className="field-label" htmlFor="cert-eligibility">
                  Кому выдаётся
                </label>
                <input
                  id="cert-eligibility"
                  className="input"
                  value={eligibility}
                  onChange={(inputEvent) => setEligibility(inputEvent.target.value)}
                  placeholder="Например: студенты МосПолитеха"
                />
              </div>

              <div className="field">
                <label className="field-label" htmlFor="cert-issuer">
                  Кто подтверждает
                </label>
                <input
                  id="cert-issuer"
                  className="input"
                  value={issuer}
                  onChange={(inputEvent) => setIssuer(inputEvent.target.value)}
                  placeholder="Например: организаторы мероприятия"
                />
              </div>

              <div className="field">
                <label className="field-label" htmlFor="cert-evidence">
                  Ссылка-основание (id источника или текст в пояснении)
                </label>
                <input
                  id="cert-evidence"
                  className="input"
                  value={evidenceSourceId}
                  onChange={(inputEvent) => setEvidenceSourceId(inputEvent.target.value)}
                  placeholder="src_… — id источника или оставьте пустым и заполните пояснение"
                />
                <span className="field-hint">
                  Для «подтверждено» нужен существующий источник-основание или пояснение ниже.
                </span>
              </div>

              <div className="field">
                <label className="field-label" htmlFor="cert-note">
                  Пояснение / ссылка-основание
                </label>
                <textarea
                  id="cert-note"
                  className="textarea"
                  value={certNote}
                  onChange={(inputEvent) => setCertNote(inputEvent.target.value)}
                  placeholder="Например: подтверждено письмом организатора от 18.11.2026"
                />
              </div>

              <p className="field-hint">
                Статус «не подтверждено» — честный ответ по умолчанию. Сайт никогда не показывает
                «справка есть», пока редактор не подтвердил это с основанием.
              </p>

              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void saveCertificate()}
                disabled={certSaving}
              >
                {certSaving ? "Сохраняем…" : "Сохранить справку"}
              </button>
            </div>
          </div>
        </section>
      </div>
    </>
  );
}
