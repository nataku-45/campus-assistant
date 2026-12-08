import type { ReactNode } from "react";
import { AlertIcon } from "./icons";

export function LoadingBlock({ label = "Загрузка…" }: { label?: string }) {
  return (
    <div className="page-state" role="status" aria-live="polite">
      <div className="skeleton" style={{ width: 190, height: 18 }} />
      <div className="skeleton" style={{ width: "70%", height: 14 }} />
      <span className="visually-hidden">{label}</span>
    </div>
  );
}

export function ErrorState({
  title = "Не удалось загрузить данные",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="page-state page-state-error" role="alert">
      <div className="row" style={{ color: "#ff9aaa" }}>
        <AlertIcon size={20} />
        <h2>{title}</h2>
      </div>
      <p>{message}</p>
      <button type="button" className="btn btn-primary" onClick={onRetry}>
        Повторить
      </button>
    </div>
  );
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="page-state">
      <h2>{title}</h2>
      {children ? <div className="muted small">{children}</div> : null}
      {action}
    </div>
  );
}

export function CardSkeletons({ count = 6 }: { count?: number }) {
  return (
    <div className="event-grid" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="card" style={{ padding: 16, display: "grid", gap: 10 }}>
          <div className="skeleton" style={{ width: "70%", height: 18 }} />
          <div className="skeleton" style={{ width: "100%", height: 12 }} />
          <div className="skeleton" style={{ width: "85%", height: 12 }} />
          <div className="skeleton" style={{ width: 90, height: 22, borderRadius: 999 }} />
        </div>
      ))}
    </div>
  );
}
