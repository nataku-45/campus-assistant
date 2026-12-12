/* ---------------------------------------------------------------------------
   API-типы строго по контракту docs/api.md. Все необязательные по контракту
   поля помечены nullable. Никаких `any` в публичных типах.
--------------------------------------------------------------------------- */

export type CertificateStatus = "confirmed_yes" | "confirmed_no" | "unknown";

export type EventStatus = "draft" | "published" | "postponed" | "cancelled" | "archived";

export type ConflictState = "conflict" | "no_conflict" | "cannot_check";

export type DraftStatus = "new" | "needs_review" | "approved" | "rejected";

export interface SourceRef {
  id: string;
  kind: string;
  url: string | null;
  retrieved_at: string | null;
  published_at: string | null;
}

export interface OrganizationRef {
  id: string;
  name: string;
  category: string | null;
}

/** Внешний проект или партнёр из раздела 7 каталога. */
export interface Partner {
  id: string;
  name: string;
  role: string | null;
  url: string | null;
  status: string;
  is_broken: boolean;
  verified_at: string | null;
}

/** Полная карточка объединения из официального каталога. */
export interface Organization {
  id: string;
  name: string;
  category: string | null;
  description: string | null;
  contact_url: string | null;
  telegram_url: string | null;
  join_info: string | null;
  source_url: string | null;
  verified_at: string | null;
  events_count: number;
  events: Event[];
}

export interface Certificate {
  status: CertificateStatus;
  eligibility: string | null;
  issuer: string | null;
  verified_at: string | null;
  note: string | null;
}

export interface Occurrence {
  id: string;
  start_at: string | null;
  end_at: string | null;
  all_day: boolean;
  time_unknown: boolean;
  timezone: string;
}

export interface Event {
  id: string;
  title: string;
  summary: string | null;
  description: string | null;
  format: string | null;
  location: string | null;
  registration_url: string | null;
  status: EventStatus;
  scope: EventScope;
  is_demo: boolean;
  updated_at: string | null;
  organization: OrganizationRef | null;
  source: SourceRef | null;
  certificate: Certificate;
  occurrences: Occurrence[];
}

export interface Group {
  id: string;
  code: string;
  faculty: string | null;
  schedule_synced_at: string | null;
}

export interface ClassSession {
  id: string;
  subject: string;
  start_at: string;
  end_at: string;
  room: string | null;
  kind: string | null;
}

export interface Schedule {
  group: Group;
  classes: ClassSession[];
  synced_at: string | null;
  source: string | null;
  state: ScheduleState;
  coverage_from: string | null;
  coverage_to: string | null;
}

export type ScheduleState = "ready" | "unavailable" | "stale" | "outside_coverage";

export interface Overlap {
  class_id: string;
  subject: string;
  room: string | null;
  start_at: string;
  end_at: string;
  overlap_minutes: number;
  kind?: "overlap" | "ongoing" | "tight";
  gap_minutes?: number | null;
  estimated?: boolean;
}

export interface Conflict {
  event_id: string;
  group_id: string | null;
  state: ConflictState;
  overlaps: Overlap[];
  schedule_synced_at: string | null;
  schedule_state?: ScheduleState | null;
  coverage_from?: string | null;
  coverage_to?: string | null;
  message: string;
  /** Окончание события не указано; проверка выполнена по оценке длительности. */
  estimated_end?: boolean;
  assumed_duration_minutes?: number | null;
}

/* ----------------------------- Редакторская часть ------------------------ */

export interface ExtractionField {
  value: string | null;
  evidence: string | null;
}

/** extraction — словарь по именам полей; значения могут быть null. */
export type Extraction = Record<string, ExtractionField | null>;

export type DraftEditableField =
  | "title"
  | "start_at"
  | "end_at"
  | "registration_deadline"
  | "location"
  | "organizer"
  | "eligibility"
  | "format"
  | "registration_url"
  | "certificate_mentioned_in_source"
  | "summary";

export interface Draft {
  id: string;
  status: DraftStatus;
  source_id: string;
  source: SourceRef;
  extraction: Extraction;
  confidence_flags: string[];
  manually_edited: boolean;
  review_note: string | null;
  created_at: string | null;
  updated_at: string | null;
  source_text: string | null;
  image_url: string | null;
  deduplicated: boolean;
}

export interface Editor {
  id: string;
  login: string;
  role: string;
}

export interface LoginResponse {
  user: Editor;
  expires_in_hours: number;
}

export interface Health {
  status: string;
  database: string;
  ai_configured: boolean;
  demo_data: boolean;
}

/* --------------------------------- Запросы ------------------------------- */

export type EventScope = "campus" | "city";

export interface CampusProject {
  id: string;
  title: string;
  source_url: string;
  label: string;
  description: string | null;
  category: string | null;
  application_url: string | null;
  checked_at: string | null;
}

export interface EventQuery {
  scope?: EventScope;
  from?: string;
  to?: string;
  q?: string;
  category?: string;
  time_unknown?: boolean;
}

export interface EventPage {
  items: Event[];
  total: number;
  categories: string[];
}

export interface DraftPatchPayload {
  fields: Partial<Record<DraftEditableField, string | null>>;
  note?: string | null;
}

export interface CertificatePayload {
  status: CertificateStatus;
  eligibility?: string | null;
  issuer?: string | null;
  evidence_source_id?: string | null;
  note?: string | null;
}

export interface EventPatchPayload {
  title?: string;
  summary?: string | null;
  description?: string | null;
  format?: string | null;
  location?: string | null;
  registration_url?: string | null;
  status?: EventStatus;
  start_at?: string | null;
  end_at?: string | null;
  time_unknown?: boolean;
}
