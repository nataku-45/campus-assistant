import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Event } from "../api/types";
import { EventCard } from "../components/EventCard";
import { InfoIcon } from "../components/icons";
import { CardSkeletons, ErrorState } from "../components/PageState";
import { useFavorites } from "../context/FavoritesContext";
import { useAsync } from "../hooks/useAsync";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export function FavoritesPage() {
  useDocumentTitle("Избранное");
  const { ids, clear, remove } = useFavorites();

  const state = useAsync(async () => {
    const results = await Promise.allSettled(ids.map((id) => api.event(id)));
    const events: Event[] = [];
    const failedIds: string[] = [];
    results.forEach((result, index) => {
      if (result.status === "fulfilled") events.push(result.value);
      else failedIds.push(ids[index]);
    });
    return { events, failedIds };
  }, [ids.join(",")]);

  const data = state.data;

  return (
    <>
      <div className="page-header">
        <div className="page-title-block">
          <span className="page-eyebrow">Избранное</span>
          <h1>Сохранённые мероприятия</h1>
          <p className="page-subtitle">
            {ids.length === 0
              ? "Здесь появятся события, которые вы отметили сердцем."
              : `Сохранено мероприятий: ${ids.length}`}
          </p>
        </div>
        {ids.length > 0 ? (
          <div className="page-actions">
            <button
              type="button"
              className="btn btn-danger btn-sm"
              onClick={() => {
                if (window.confirm("Очистить избранное в этом браузере?")) clear();
              }}
            >
              Очистить избранное
            </button>
          </div>
        ) : null}
      </div>

      <div className="fav-note">
        <InfoIcon size={16} />
        <span>Избранное хранится только в этом браузере и не синхронизируется.</span>
      </div>

      {ids.length === 0 ? (
        <div className="page-state">
          <h2>В избранном пока пусто</h2>
          <p>
            Откройте каталог или календарь и нажмите на сердце в карточке мероприятия — событие
            сохранится здесь.
          </p>
          <Link className="btn btn-primary" to="/catalog">
            Перейти в каталог
          </Link>
        </div>
      ) : state.loading ? (
        <CardSkeletons count={3} />
      ) : state.error ? (
        <ErrorState message={state.error.message} onRetry={state.reload} />
      ) : (
        <>
          {data && data.failedIds.length > 0 ? (
            <div className="alert alert-error" role="status" style={{ marginBottom: 14 }}>
              Недоступны сохранённые мероприятия: {data.failedIds.length}. Возможно, их сняли с
              публикации.
              <div style={{ marginTop: 8, display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    for (const failedId of data.failedIds) remove(failedId);
                  }}
                >
                  Убрать недоступные
                </button>
                <button type="button" className="btn btn-sm" onClick={state.reload}>
                  Повторить
                </button>
              </div>
            </div>
          ) : null}
          <div className="event-grid">
            {(data?.events ?? []).map((event) => (
              <EventCard key={event.id} event={event} />
            ))}
          </div>
        </>
      )}
    </>
  );
}
