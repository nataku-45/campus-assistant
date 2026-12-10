/* ---------------------------------------------------------------------------
   Единая обёртка fetch: credentials, таймаут, разбор ошибок контракта.
   Ошибки приходят как {"detail": "текст"} или {"detail": {"errors": [...]}}.
--------------------------------------------------------------------------- */

import type { PlannerRequest, PlannerResult } from "./planner";
import type {
  CampusProject,
  CertificatePayload,
  Conflict,
  Draft,
  DraftPatchPayload,
  DraftStatus,
  Editor,
  Event,
  EventPage,
  EventPatchPayload,
  EventQuery,
  Group,
  Health,
  LoginResponse,
  Organization,
  Partner,
  Schedule,
} from "./types";

const API_BASE = "/api";
const TIMEOUT_MS = 15000;

export class ApiError extends Error {
  readonly status: number;
  readonly errors: string[];

  constructor(status: number, message: string, errors: string[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errors = errors;
  }
}

type QueryValue = string | number | boolean | null | undefined;

function buildQuery(params?: Record<string, QueryValue>): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

interface ErrorPayload {
  detail?: unknown;
}

function parseErrors(detail: unknown): string[] {
  if (typeof detail === "string") return [];
  if (!detail || typeof detail !== "object") return [];
  const errors = (detail as { errors?: unknown }).errors;
  if (!Array.isArray(errors)) return [];
  return errors.filter((item): item is string => typeof item === "string");
}

function messageFromDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  const errors = parseErrors(detail);
  if (errors.length > 0) return errors.join("; ");
  if (detail && typeof detail === "object") {
    const message = (detail as { message?: unknown }).message;
    if (typeof message === "string" && message.trim()) return message;
  }
  return fallback;
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), TIMEOUT_MS);
  const external = options.signal;
  const onAbort = () => controller.abort();
  if (external) {
    if (external.aborted) controller.abort();
    else external.addEventListener("abort", onAbort, { once: true });
  }

  try {
    let response: Response;
    try {
      response = await fetch(`${API_BASE}${path}`, {
        method: options.method ?? "GET",
        credentials: "include",
        headers:
          options.body === undefined
            ? { Accept: "application/json" }
            : { Accept: "application/json", "Content-Type": "application/json" },
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
        signal: controller.signal,
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        throw new ApiError(0, "Сервер не ответил вовремя. Попробуйте ещё раз.");
      }
      throw new ApiError(0, "Не удалось связаться с сервером. Проверьте подключение.");
    }

    if (response.status === 204) {
      return undefined as T;
    }

    let payload: unknown = null;
    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("application/json")) {
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
    } else {
      try {
        payload = await response.text();
      } catch {
        payload = null;
      }
    }

    if (!response.ok) {
      const detail = (payload as ErrorPayload | null)?.detail;
      throw new ApiError(
        response.status,
        messageFromDetail(detail, `Ошибка запроса (${response.status})`),
        parseErrors(detail),
      );
    }

    return payload as T;
  } finally {
    window.clearTimeout(timer);
    external?.removeEventListener("abort", onAbort);
  }
}

function segments(...parts: Array<string | number>): string {
  return parts.map((part) => encodeURIComponent(String(part))).join("/");
}

export interface ChatReply {
  reply: string;
  ai: boolean;
  remaining: number;
  limit: number;
}

export const api = {
  health: () => request<Health>("/health"),

  groups: (q?: string) => request<Group[]>(`/groups${buildQuery({ q })}`),

  schedule: (groupId: string, from: string, to: string) =>
    request<Schedule>(`/groups/${encodeURIComponent(groupId)}/schedule${buildQuery({ from, to })}`),

  recommend: (body: PlannerRequest, signal: AbortSignal) =>
    request<PlannerResult>("/planner/recommendations", { method: "POST", body, signal }),

  chat: (message: string, history: Array<{ role: "user" | "assistant"; content: string }>) =>
    request<ChatReply>("/chat", { method: "POST", body: { message, history } }),

  events: (query: EventQuery = {}) =>
    request<Event[]>(
      `/events${buildQuery({
        from: query.from,
        to: query.to,
        q: query.q,
        category: query.category,
        scope: query.scope,
        time_unknown: query.time_unknown ? "true" : undefined,
      })}`,
    ),

  eventsPage: (query: Omit<EventQuery, "time_unknown"> & {
    offset?: number; include_undated?: boolean; upcoming?: boolean;
  }, signal?: AbortSignal) =>
    request<EventPage>(`/events/page${buildQuery({ ...query, limit: 30 })}`, { signal }),

  event: (eventId: string) => request<Event>(`/events/${encodeURIComponent(eventId)}`),

  organizations: (query: { q?: string; category?: string } = {}) =>
    request<Organization[]>(`/organizations${buildQuery(query)}`),

  organization: (organizationId: string) =>
    request<Organization>(`/organizations/${encodeURIComponent(organizationId)}`),

  partners: () => request<Partner[]>("/partners"),
  projects: (q?: string) => request<CampusProject[]>(`/projects${buildQuery({ q })}`),

  conflicts: (eventId: string, groupId: string | null, occurrenceId?: string) =>
    request<Conflict>(
      `/conflicts${buildQuery({ eventId, groupId: groupId ?? undefined, occurrence_id: occurrenceId })}`,
    ),

  admin: {
    login: (login: string, password: string) =>
      request<LoginResponse>("/admin/login", { method: "POST", body: { login, password } }),

    logout: () => request<void>("/admin/logout", { method: "POST" }),

    me: () => request<Editor>("/admin/me"),

    drafts: (status?: DraftStatus, limit = 100) =>
      request<Draft[]>(`/admin/drafts${buildQuery({ status, limit })}`),

    draft: (draftId: string) => request<Draft>(`/admin/drafts/${encodeURIComponent(draftId)}`),

    patchDraft: (draftId: string, payload: DraftPatchPayload) =>
      request<Draft>(`/admin/drafts/${encodeURIComponent(draftId)}`, {
        method: "PATCH",
        body: payload,
      }),

    approveDraft: (draftId: string) =>
      request<Event>(`/admin/drafts/${encodeURIComponent(draftId)}/approve`, { method: "POST" }),

    rejectDraft: (draftId: string, note: string) =>
      request<Draft>(`/admin/drafts/${encodeURIComponent(draftId)}/reject`, {
        method: "POST",
        body: { note },
      }),

    events: (query: { q?: string; limit?: number } = {}) =>
      request<Event[]>(`/admin/events${buildQuery(query)}`),

    event: (eventId: string) => request<Event>(`/admin/events/${encodeURIComponent(eventId)}`),

    patchEvent: (eventId: string, payload: EventPatchPayload) =>
      request<Event>(`/admin/events/${encodeURIComponent(eventId)}`, {
        method: "PATCH",
        body: payload,
      }),

    updateCertificate: (eventId: string, payload: CertificatePayload) =>
      request<Event>(`/admin/events/${encodeURIComponent(eventId)}/certificate`, {
        method: "PUT",
        body: payload,
      }),

    sourceImageUrl: (sourceId: string) =>
      `/api/admin/sources/${segments(sourceId)}/image`,
  },
};

/** Афиша источника отдаётся только с cookie-сессией — грузим через fetch. */
export async function fetchImageObjectUrl(path: string): Promise<string> {
  const response = await fetch(path, { credentials: "include" });
  if (!response.ok) {
    throw new ApiError(response.status, "Не удалось загрузить афишу");
  }
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}
