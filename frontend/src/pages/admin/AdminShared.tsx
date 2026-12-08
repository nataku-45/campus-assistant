import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { ApiError } from "../../api/client";
import { CloseIcon, InfoIcon } from "../../components/icons";

/**
 * Афиша источника отдаётся только с cookie-сессией редактора, поэтому
 * грузим её через fetch с credentials и показываем как blob-URL.
 */
export function AuthorizedImage({ url, alt }: { url: string; alt: string }) {
  const [src, setSrc] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setLoading(true);
    setError(null);
    setSrc(null);

    void (async () => {
      try {
        const response = await fetch(url, { credentials: "include" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const blob = await response.blob();
        objectUrl = URL.createObjectURL(blob);
        if (!cancelled) setSrc(objectUrl);
      } catch (fetchError) {
        if (!cancelled) {
          const message = fetchError instanceof Error ? fetchError.message : "неизвестная ошибка";
          setError(`Не удалось загрузить афишу (${message})`);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url]);

  return (
    <div className="poster-frame">
      {loading ? <p className="poster-state">Загружаем афишу…</p> : null}
      {error ? <p className="poster-state">{error}</p> : null}
      {src ? <img src={src} alt={alt} /> : null}
    </div>
  );
}

export function Alerts({ error }: { error: ApiError | null }) {
  if (!error) return null;
  return (
    <div className="alert alert-error" role="alert">
      <div className="row" style={{ gap: 8 }}>
        <InfoIcon size={16} />
        <strong>Ошибка</strong>
      </div>
      <p style={{ marginTop: 6 }}>{error.message}</p>
      {error.errors.length > 0 ? (
        <ul>
          {error.errors.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function Toast({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <div className="alert alert-success" role="status" aria-live="polite">
      <div className="row" style={{ justifyContent: "space-between", gap: 12 }}>
        <span>{message}</span>
        <button
          type="button"
          className="icon-btn"
          onClick={onClose}
          aria-label="Скрыть сообщение"
          title="Скрыть"
        >
          <CloseIcon size={15} />
        </button>
      </div>
    </div>
  );
}

export function AdminBackLink({ to, label }: { to: string; label: string }) {
  return (
    <Link to={to} className="btn btn-ghost btn-sm" style={{ alignSelf: "flex-start" }}>
      ← {label}
    </Link>
  );
}
