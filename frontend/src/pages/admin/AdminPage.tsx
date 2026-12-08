import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../../api/client";
import type { Draft, Editor } from "../../api/types";
import { eventStatusLabel } from "../../components/Badges";
import { useAsync } from "../../hooks/useAsync";
import { useDocumentTitle } from "../../hooks/useDocumentTitle";
import { formatDateTime } from "../../lib/date";
import { eventWhenLabel } from "../../lib/event";
import { DRAFT_STATUS_LABELS } from "../../lib/draft";
import { humanizeFlag, isDangerFlag } from "../../lib/flags";
import { Alerts } from "./AdminShared";

export function AdminPage() {
  useDocumentTitle("Редактор");
  const meState = useAsync(() => api.admin.me(), []);

  if (meState.loading) {
    return (
      <div className="stack" aria-live="polite">
        <div className="skeleton" style={{ height: 26, width: 220 }} />
        <div className="skeleton" style={{ height: 120, borderRadius: 20 }} />
        <div className="skeleton" style={{ height: 120, borderRadius: 20 }} />
      </div>
    );
  }

  if (!meState.data) {
    if (meState.error && meState.error.status !== 401) {
      return (
        <div className="page-state page-state-error" role="alert">
          <h2>Редакторская панель недоступна</h2>
          <p>{meState.error.message}</p>
          <button type="button" className="btn btn-primary" onClick={meState.reload}>
            Повторить
          </button>
        </div>
      );
    }
    return <LoginView onSuccess={meState.reload} />;
  }

  return <AdminDashboard editor={meState.data} onLoggedOut={meState.reload} />;
}

function LoginView({ onSuccess }: { onSuccess: () => void }) {
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const submit = async (formEvent: FormEvent<HTMLFormElement>) => {
    formEvent.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await api.admin.login(login.trim(), password);
      onSuccess();
    } catch (loginError) {
      setError(
        loginError instanceof ApiError
          ? loginError
          : new ApiError(0, "Не удалось войти. Попробуйте ещё раз."),
      );
      setSubmitting(false);
    }
  };

  return (
    <div className="login-wrap">
      <div>
        <span className="page-eyebrow">Редактор</span>
        <h1>Вход в редакторскую панель</h1>
      </div>
      <p>
        Публичная часть доступна без входа. Редактор проверяет черновики, справки и расписание.
      </p>

      {error ? <Alerts error={error} /> : null}

      <form className="stack" onSubmit={submit}>
        <div className="field">
          <label className="field-label" htmlFor="admin-login">
            Логин
          </label>
          <input
            id="admin-login"
            className="input"
            autoComplete="username"
            value={login}
            onChange={(event) => setLogin(event.target.value)}
            required
            minLength={2}
          />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="admin-password">
            Пароль
          </label>
          <input
            id="admin-password"
            className="input"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            minLength={6}
          />
        </div>
        <button type="submit" className="btn btn-primary" disabled={submitting}>
          {submitting ? "Входим…" : "Войти"}
        </button>
      </form>
      <p className="dim small">
        Без cookie-сессии редакторские запросы возвращают 401. Сессия HttpOnly, живёт 12 часов.
      </p>
    </div>
  );
}

function AdminDashboard({ editor, onLoggedOut }: { editor: Editor; onLoggedOut: () => void }) {
  const draftsState = useAsync(() => api.admin.drafts(), []);
  const eventsState = useAsync(() => api.admin.events({ limit: 50 }), []);
  const [logoutError, setLogoutError] = useState<ApiError | null>(null);

  const logout = async () => {
    setLogoutError(null);
    try {
      await api.admin.logout();
      onLoggedOut();
    } catch (error) {
      setLogoutError(
        error instanceof ApiError ? error : new ApiError(0, "Не удалось выйти из сессии"),
      );
    }
  };

  const drafts: Draft[] = draftsState.data ?? [];
  const needsReview = drafts.filter(
    (draft) => draft.status === "needs_review" || draft.status === "new",
  );

  return (
    <>
      <div className="page-header">
        <div className="page-title-block">
          <span className="page-eyebrow">Редактор</span>
          <h1>Очередь проверки</h1>
          <p className="page-subtitle">
            Черновики из импорта и события: проверьте поля и справки до публикации.
          </p>
        </div>
      </div>

      <div className="admin-bar">
        <div className="admin-bar-user">
          Вы вошли как <strong>{editor.login}</strong>
          <span className="badge">{editor.role}</span>
        </div>
        <div className="admin-bar-spacer" />
        <button type="button" className="btn btn-sm" onClick={logout}>
          Выйти
        </button>
      </div>

      {logoutError ? <Alerts error={logoutError} /> : null}

      <div className="admin-layout">
        <section className="admin-panel" aria-labelledby="drafts-heading">
          <div className="admin-panel-head">
            <h2 id="drafts-heading">Черновики</h2>
            <span className="badge">
              требуют проверки: {needsReview.length} из {drafts.length}
            </span>
          </div>

          {draftsState.loading ? (
            <div className="admin-panel-body" aria-live="polite">
              <div className="skeleton" style={{ height: 56 }} />
              <div className="skeleton" style={{ height: 56 }} />
            </div>
          ) : draftsState.error ? (
            <div className="admin-panel-body">
              <Alerts error={draftsState.error} />
              <div>
                <button type="button" className="btn btn-sm" onClick={draftsState.reload}>
                  Повторить
                </button>
              </div>
            </div>
          ) : drafts.length === 0 ? (
            <p className="admin-panel-body muted small">Очередь пуста — новых черновиков нет.</p>
          ) : (
            <div className="draft-list">
              {drafts.map((draft) => {
                const title = draft.extraction.title?.value ?? "Без названия";
                return (
                  <article className="draft-row" key={draft.id}>
                    <div className="draft-row-head">
                      <span className={`badge badge-status-${draft.status}`}>
                        {DRAFT_STATUS_LABELS[draft.status]}
                      </span>
                      {draft.manually_edited ? (
                        <span className="badge">правка редактора</span>
                      ) : null}
                      {draft.deduplicated ? <span className="badge">дубликат</span> : null}
                    </div>
                    <h3 className="draft-row-title">
                      <Link to={`/admin/drafts/${draft.id}`}>{title}</Link>
                    </h3>
                    <div className="draft-row-meta">
                      <span className="mono">{draft.id}</span>
                      {draft.updated_at ? <span>{formatDateTime(draft.updated_at)}</span> : null}
                    </div>
                    {draft.confidence_flags.length > 0 ? (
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
                    ) : null}
                  </article>
                );
              })}
            </div>
          )}
        </section>

        <section className="admin-panel" aria-labelledby="events-heading">
          <div className="admin-panel-head">
            <h2 id="events-heading">Мероприятия</h2>
            <span className="badge">включая черновики и отменённые</span>
          </div>
          {eventsState.loading ? (
            <div className="admin-panel-body" aria-live="polite">
              <div className="skeleton" style={{ height: 48 }} />
              <div className="skeleton" style={{ height: 48 }} />
            </div>
          ) : eventsState.error ? (
            <div className="admin-panel-body">
              <Alerts error={eventsState.error} />
              <div>
                <button type="button" className="btn btn-sm" onClick={eventsState.reload}>
                  Повторить
                </button>
              </div>
            </div>
          ) : (eventsState.data ?? []).length === 0 ? (
            <p className="admin-panel-body muted small">Мероприятий пока нет.</p>
          ) : (
            <div className="draft-list">
              {(eventsState.data ?? []).map((event) => (
                <Link className="admin-event-row" key={event.id} to={`/admin/events/${event.id}`}>
                  <span className={`badge badge-status-${event.status}`}>
                    {eventStatusLabel(event.status)}
                  </span>
                  <span className="admin-event-row-main">
                    <span className="admin-event-row-title">{event.title}</span>
                    <span className="admin-event-row-meta">
                      {eventWhenLabel(event)}
                      {event.location ? ` · ${event.location}` : ""}
                    </span>
                  </span>
                </Link>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  );
}
