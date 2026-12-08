import type { Conflict } from "../api/types";
import { pluralMinutes } from "./date";

export function totalOverlapMinutes(conflict: Conflict): number {
  return conflict.overlaps.reduce((sum, overlap) => sum + overlap.overlap_minutes, 0);
}

/** Текст бейджа на блоке календаря: «Пересекается с парой · 30 мин». */
export function conflictBadgeText(conflict: Conflict): string {
  if (conflict.state !== "conflict") return "";
  const minutes = totalOverlapMinutes(conflict);
  const base = conflict.overlaps.length > 1 ? `Пересекается с ${conflict.overlaps.length} парами` : "Пересекается с парой";
  return minutes > 0 ? `${base} · ${minutes} ${pluralMinutes(minutes)}` : base;
}

export function conflictHeadline(conflict: Conflict): string {
  if (conflict.state === "conflict") {
    return conflict.overlaps.length > 1
      ? `Пересекается с ${conflict.overlaps.length} парами`
      : "Пересекается с парой";
  }
  if (conflict.state === "no_conflict") return "Пересечений с парами нет";
  return "Не удалось проверить пересечения";
}
