import type { Event, EventScope, Occurrence } from "./types";

export type PlannerSlot = "window" | "after_classes" | "free_day" | "before_classes";
export type PlannerTiming = "any" | Exclude<PlannerSlot, "before_classes">;
export type PlannerScope = "all" | EventScope;

export interface PlannerRequest {
  group_id: string;
  from: string;
  to: string;
  scope: PlannerScope;
  timing: PlannerTiming;
  query: string;
  use_ai: boolean;
  limit: number;
}

export interface Recommendation {
  event: Event;
  occurrence: Occurrence;
  timing: PlannerSlot;
  reason: string;
  score: number;
  estimated_end: boolean;
  assumed_duration_minutes?: number | null;
}

export interface PlannerResult {
  group_id: string;
  from: string;
  to: string;
  schedule_state: "ready" | "unavailable" | "stale" | "outside_coverage";
  schedule_synced_at: string | null;
  schedule_source: string | null;
  ai_state: "not_requested" | "used" | "fallback";
  message: string;
  recommendations: Recommendation[];
  excluded: { conflict: number; unverified: number };
  estimated: number;
}
