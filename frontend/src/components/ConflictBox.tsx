import type { Conflict } from "../api/types";
import { dayFromIso, formatDateTime, formatDayMonth, formatLongDate, formatTimeRange, parseDayKey, pluralMinutes } from "../lib/date";
import { conflictHeadline, totalOverlapMinutes } from "../lib/conflict";
import { AlertIcon, ClockIcon, InfoIcon } from "./icons";

export function ConflictBox({
  conflict,
  loading = false,
  groupCode,
  onRetry,
}: {
  conflict: Conflict | null;
  loading?: boolean;
  groupCode?: string;
  onRetry?: () => void;
}) {
  if (loading) {
    return (
      <div className="conflict-box" data-state="cannot_check" role="status" aria-live="polite">
        <div className="conflict-box-head">
          <ClockIcon size={16} />
          Проверяем пересечения с парами…
        </div>
      </div>
    );
  }

  if (!conflict) {
    return (
      <div className="conflict-box" data-state="cannot_check">
        <div className="conflict-box-head">
          <InfoIcon size={16} />
          Проверка пересечений недоступна
        </div>
        {onRetry && <button className="btn btn-sm" type="button" onClick={onRetry}>Повторить проверку</button>}
      </div>
    );
  }

  const minutes = totalOverlapMinutes(conflict);
  const first = conflict.coverage_from ? parseDayKey(conflict.coverage_from) : null;
  const last = conflict.coverage_to ? parseDayKey(conflict.coverage_to) : null;
  const estimateMinutes = conflict.assumed_duration_minutes ?? 120;
  const estimateLabel = estimateMinutes === 120 ? "2 часа" : `${estimateMinutes} минут`;

  return (
    <div className="conflict-box" data-state={conflict.state} data-estimated={conflict.estimated_end || undefined}>
      <div className="conflict-box-head">
        {conflict.state === "conflict" ? <AlertIcon size={16} /> : <InfoIcon size={16} />}
        {conflictHeadline(conflict)}
        {conflict.state === "conflict" && minutes > 0 ? (
          <span className="dim small">
            · {minutes} {pluralMinutes(minutes)}
          </span>
        ) : null}
      </div>
      <p>{conflict.message}</p>
      {conflict.estimated_end ? (
        <p className="conflict-estimate">
          Время окончания не указано — проверка по оценке {estimateLabel}. Это ориентир, а не точное время из афиши.
        </p>
      ) : null}
      {conflict.state === "conflict" && conflict.overlaps.length > 0 ? (
        <div className="conflict-overlaps">
          {conflict.overlaps.map((overlap) => {
            const day = dayFromIso(overlap.start_at);
            return (
            <div className="conflict-overlap" key={overlap.class_id}>
              <strong>{overlap.subject}</strong>
              <span>
                {day ? `${formatDayMonth(day)} · ` : ""}{formatTimeRange(overlap.start_at, overlap.end_at)}
                {overlap.room ? ` · ${overlap.room}` : ""}
              </span>
              <span>
                {overlap.kind === "ongoing" ? "Пара ещё идёт — вы не успеете"
                  : overlap.kind === "tight" ? `До события ${overlap.gap_minutes ?? 0} мин — не успеете`
                    : `Пересечение: ${overlap.overlap_minutes ? `${overlap.overlap_minutes} мин` : "меньше минуты"}`}
              </span>
            </div>
            );
          })}
        </div>
      ) : null}
      {(groupCode || (first && last) || conflict.schedule_synced_at) && <div className="conflict-context">
        {groupCode && <p>Группа: <strong>{groupCode}</strong></p>}
        {first && last && <p>Период расписания: {formatLongDate(first)} — {formatLongDate(last)}</p>}
        {conflict.schedule_synced_at && <p>Сверено: {formatDateTime(conflict.schedule_synced_at)}</p>}
      </div>}
    </div>
  );
}
