import type { Conflict } from "../api/types";
import { pluralMinutes } from "./date";

export function totalOverlapMinutes(conflict: Conflict): number {
  return conflict.overlaps.reduce((sum, overlap) => sum + (overlap.kind === "tight" ? 0 : overlap.overlap_minutes), 0);
}

export function isTightConflict(conflict: Conflict): boolean {
  return conflict.state === "conflict" && conflict.overlaps.some((overlap) => overlap.kind === "tight" || overlap.kind === "ongoing");
}

/** Текст бейджа на блоке календаря: «Не успеваете из-за пары». */
export function conflictBadgeText(conflict: Conflict): string {
  if (conflict.state !== "conflict") return "";
  if (conflict.estimated_end) return "Возможно пересечение · оценка";
  if (isTightConflict(conflict)) return "Не успеваете из-за пары";
  const minutes = totalOverlapMinutes(conflict);
  const base = conflict.overlaps.length > 1 ? `Пересекается с ${conflict.overlaps.length} парами` : "Пересекается с парой";
  return minutes > 0 ? `${base} · ${minutes} ${pluralMinutes(minutes)}` : base;
}

export function conflictHeadline(conflict: Conflict): string {
  if (conflict.state === "conflict") {
    if (conflict.estimated_end) return "Возможен конфликт по оценке";
    if (isTightConflict(conflict)) return "Не успеваете из-за пары";
    return conflict.overlaps.length > 1
      ? `Пересекается с ${conflict.overlaps.length} парами`
      : "Пересекается с парой";
  }
  if (conflict.state === "no_conflict") return "Пересечений с парами нет";
  if (conflict.estimated_end) return "Проверка по оценке";
  return "Не удалось проверить пересечения";
}
