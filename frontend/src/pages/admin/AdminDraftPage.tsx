import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError } from "../../api/client";
import type { Draft, DraftEditableField, Event } from "../../api/types";
import { useAsync } from "../../hooks/useAsync";
import { useDocumentTitle } from "../../hooks/useDocumentTitle";
import { formatDateTime, isoToDateTimeLocal, dateTimeLocalToIso, isValidHttpUrl } from "../../lib/date";
import {
  DRAFT_FIELDS,
  DRAFT_STATUS_LABELS,
  draftFieldEvidence,
  draftFieldValue,
} from "../../lib/draft";
import { humanizeFlag, isDangerFlag } from "../../lib/flags";
import { AdminBackLink, Alerts, AuthorizedImage, Toast } from "./AdminShared";

export function AdminDraftPage() {
  const { id = "" } = useParams<{ id: string }>();
  useDocumentTitle("Проверка черновика");
  const state = useAsync(() => api.admin.draft(id), [id]);

  if (state.loading) {
    return (
      <div className="stack" aria-live="polite">
        <div className="skeleton" style={{ height: 26, width: 260 }} />
        <div className="skeleton" style={{ height: 340, borderRadius: 20 }} />
      </div>
    );
  }

  if (state.error || !state.data) {
    return (
      <div className="stack">
        <AdminBackLink to="/admin" label="К очереди" />
        <div className="page-state page-state-error" role="alert">
          <h2>Черновик недоступен</h2>
          <p>{state.error?.message ?? "Черновик не найден"}</p>
          <button type="button" className="btn btn-primary" onClick={state.reload}>
            Повторить
          </button>
        </div>
      </div>
    );
  }

  return <DraftReview key={state.data.id} initial={state.data} />;
}

function initialValues(draft: Draft): Record<string, string> {
  const values: Record<string, string> = {};
  for (const field of DRAFT_FIELDS) {
    const raw = draftFieldValue(draft.extraction, field.name);
    values[field.name] = field.type === "datetime-local" ? isoToDateTimeLocal(raw || null) : raw;
  }
  return values;
}

function DraftReview({ initial }: { initial: Draft }) {
  const [draft, setDraft] = useState<Draft>(initial);
  const [values, setValues] = useState<Record<string, string>>(() => initialValues(initial));
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [publishedEvent, setPublishedEvent] = useState<Event | null>(null);

  const processed = draft.status === "approved" || draft.status === "rejected";
  const title = draftFieldValue(draft.extraction, "title") || "Без названия";

  const buildFields = () => {
    const fields: Partial<Record<DraftEditableField, string | null>> = {};
    for (const field of DRAFT_FIELDS) {
      const raw = values[field.name]?.trim() ?? "";
      if (!raw) {
        fields[field.name] = null;
        continue;
      }
      fields[field.name] = field.type === "datetime-local" ? dateTimeLocalToIso(raw) : raw;
    }
    return fields;
  };

  const save = async () => {
    setSaving(true);
    setActionError(null);
    setToast(null);
    try {
      const updated = await api.admin.patchDraft(draft.id, {
        fields: buildFields(),
        note: note.trim() || undefined,
      });
      setDraft(updated);
      setValues(initialValues(updated));
      setNote("");
      setToast("Изменения сохранены. Статус снова «требует проверки».");
    } catch (error) {
      setActionError(error instanceof ApiError ? error : new ApiError(0, "Не удалось сохранить"));
    } finally {
      setSaving(false);
    }
  };

  const approve = async () => {
    setSaving(true);
    setActionError(null);
    setToast(null);
    try {
      const event = await api.admin.approveDraft(draft.id);
      setPublishedEvent(event);
      setDraft({ ...draft, status: "approved" });
      setToast("Черновик опубликован.");
    } catch (error) {
      setActionError(
        error instanceof ApiError ? error : new ApiError(0, "Не удалось опубликовать"),
      );
    } finally {
      setSaving(false);
    }
  };

  const reject = async () => {
    const reason = window.prompt("Причина отклонения (минимум 3 символа)");
    if (reason === null) return;
    const trimmed = reason.trim();
    if (trimmed.length < 3) {
      setActionError(new ApiError(0, "Причина отклонения должна быть не короче 3 символов"));
      return;
    }
    setSaving(true);
    setActionError(null);
    setToast(null);
    try {
      const updated = await api.admin.rejectDraft(draft.id, trimmed);
      setDraft(updated);
      setToast("Черновик отклонён.");
    } catch (error) {
      setActionError(error instanceof ApiError ? error : new ApiError(0, "Не удалось отклонить"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <div className="page-header">
        <div className="page-title-block">
          <AdminBackLink to="/admin" label="К очереди" />
          <span className="page-eyebrow">Проверка черновика</span>
          <h1>{title}</h1>
          <div className="review-meta">
            <span>
              <strong>Статус:</strong> {DRAFT_STATUS_LABELS[draft.status]}
            </span>
            <span>
              <strong>Id:</strong> <span className="mono">{draft.id}</span>
            </span>
            {draft.updated_at ? <span>обновлён {formatDateTime(draft.updated_at)}</span> : null}
          </div>
        </div>
      </div>

      {processed ? (
        <div className="alert" style={{ marginBottom: 14 }} role="status">
          {draft.status === "approved"
            ? "Черновик уже опубликован — поля только для чтения."
            : "Черновик отклонён — поля только для чтения."}
        </div>
      ) : null}

      {toast ? (
        <div style={{ marginBottom: 14 }}>
          <Toast message={toast} onClose={() => setToast(null)} />
        </div>
      ) : null}

      {publishedEvent ? (
        <div className="alert alert-success" style={{ marginBottom: 14 }}>
          Опубликовано: <strong>{publishedEvent.title}</strong>.{" "}
          <Link className="link-external" to={`/admin/events/${publishedEvent.id}`}>
            Открыть карточку мероприятия
          </Link>
        </div>
      ) : null}

      <div className="review-grid">
        <div className="review-column">
          <section className="admin-panel">
            <div className="admin-panel-head">
              <h2>Исходный материал</h2>
              {draft.deduplicated ? <span className="badge">повторный импорт</span> : null}
            </div>
            <div className="admin-panel-body">
              <div className="review-meta">
                <span>
                  <strong>Тип:</strong> {draft.source.kind}
                </span>
                {draft.source.retrieved_at ? (
                  <span>получено {formatDateTime(draft.source.retrieved_at)}</span>
                ) : null}
              </div>
              {isValidHttpUrl(draft.source.url) ? (
                <a
                  className="link-external small"
                  href={draft.source.url ?? undefined}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {draft.source.url}
                </a>
              ) : (
                <p className="dim small">Ссылка на источник не указана</p>
              )}

              {draft.review_note ? <div className="review-note">{draft.review_note}</div> : null}

              {draft.source_text ? (
                <pre className="source-text">{draft.source_text}</pre>
              ) : (
                <p className="muted small">Текст источника не сохранён.</p>
              )}

              {draft.image_url ? (
                <AuthorizedImage url={draft.image_url} alt={`Афиша: ${title}`} />
              ) : (
                <p className="dim small">Афиши нет.</p>
              )}

              <div>
                <h3 className="field-label" style={{ marginBottom: 6 }}>
                  Флаги проверки
                </h3>
                {draft.confidence_flags.length === 0 ? (
                  <p className="flags-empty">Флагов нет.</p>
                ) : (
                  <div className="flag-list">
                    {draft.confidence_flags.map((flag, index) => (
                      <span
                        key={`${flag}-${index}`}
                        className={`flag-badge${isDangerFlag(flag) ? " flag-badge-danger" : ""}`}
                      >
                        {humanizeFlag(flag)}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </section>
        </div>

        <div className="review-column">
          <section className="admin-panel">
            <div className="admin-panel-head">
              <h2>Поля мероприятия</h2>
              {draft.manually_edited ? <span className="badge">правка редактора</span> : null}
            </div>
            <div className="admin-panel-body">
              <Alerts error={actionError} />

              <form
                className="review-form"
                onSubmit={(formEvent) => {
                  formEvent.preventDefault();
                  void save();
                }}
              >
                <div className="form-grid">
                  {DRAFT_FIELDS.map((field) => {
                    const evidence = draftFieldEvidence(draft.extraction, field.name);
                    const value = values[field.name] ?? "";
                    const inputId = `draft-field-${field.name}`;
                    return (
                      <div
                        className={`field${field.span ? " span-2" : ""}`}
                        key={field.name}
                      >
                        <label className="field-label" htmlFor={inputId}>
                          {field.label}
                        </label>
                        {field.type === "textarea" ? (
                          <textarea
                            id={inputId}
                            className="textarea"
                            rows={field.rows ?? 4}
                            value={value}
                            disabled={processed || saving}
                            onChange={(event) =>
                              setValues((prev) => ({ ...prev, [field.name]: event.target.value }))
                            }
                          />
                        ) : (
                          <input
                            id={inputId}
                            className="input"
                            type={field.type}
                            value={value}
                            disabled={processed || saving}
                            onChange={(event) =>
                              setValues((prev) => ({ ...prev, [field.name]: event.target.value }))
                            }
                          />
                        )}
                        {field.hint ? <span className="field-hint">{field.hint}</span> : null}
                        {evidence ? (
                          <span className="extraction-evidence">Из источника: «{evidence}»</span>
                        ) : null}
                      </div>
                    );
                  })}

                  <div className="field span-2">
                    <label className="field-label" htmlFor="draft-note">
                      Комментарий к правке (необязательно)
                    </label>
                    <input
                      id="draft-note"
                      className="input"
                      value={note}
                      disabled={processed || saving}
                      onChange={(event) => setNote(event.target.value)}
                      placeholder="Например: уточнил место у организатора"
                    />
                  </div>
                </div>

                <div className="review-actions">
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={processed || saving}
                  >
                    {saving ? "Сохраняем…" : "Сохранить"}
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => void approve()}
                    disabled={processed || saving}
                  >
                    Опубликовать
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger"
                    onClick={() => void reject()}
                    disabled={draft.status === "approved" || saving}
                  >
                    Отклонить
                  </button>
                </div>
              </form>

              <div className="review-meta">
                <span>
                  Справка упомянута в источнике:{" "}
                  <strong>
                    {draftFieldValue(draft.extraction, "certificate_mentioned_in_source") ||
                      "нет данных"}
                  </strong>
                </span>
              </div>
              <p className="dim small">
                Упоминание справки в тексте — не подтверждение. Статус справки подтверждается
                отдельно в карточке мероприятия.
              </p>
            </div>
          </section>
        </div>
      </div>
    </>
  );
}
