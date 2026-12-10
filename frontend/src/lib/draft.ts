import type {
  CertificateStatus,
  Draft,
  DraftEditableField,
  Extraction,
  ExtractionField,
} from "../api/types";

export const DRAFT_STATUS_LABELS: Record<Draft["status"], string> = {
  new: "Новый",
  needs_review: "Требует проверки",
  approved: "Опубликован",
  rejected: "Отклонён",
};

export const CERTIFICATE_STATUS_OPTIONS: Array<{ value: CertificateStatus; label: string }> = [
  { value: "confirmed_yes", label: "Подтверждено: служебный пропуск выдаётся" },
  { value: "confirmed_no", label: "Подтверждено: пропуска нет" },
  { value: "unknown", label: "Не подтверждено" },
];

export function extractionField(
  extraction: Extraction,
  name: DraftEditableField,
): ExtractionField | null {
  const value = extraction[name];
  if (!value) return null;
  return value;
}

export function draftFieldValue(extraction: Extraction, name: DraftEditableField): string {
  return extractionField(extraction, name)?.value ?? "";
}

export function draftFieldEvidence(extraction: Extraction, name: DraftEditableField): string {
  return extractionField(extraction, name)?.evidence ?? "";
}

export interface DraftFieldConfig {
  name: DraftEditableField;
  label: string;
  type: "text" | "textarea" | "datetime-local" | "url";
  hint?: string;
  span?: boolean;
  rows?: number;
}

export const DRAFT_FIELDS: DraftFieldConfig[] = [
  { name: "title", label: "Название", type: "text", span: true },
  { name: "start_at", label: "Начало", type: "datetime-local", hint: "Московское время" },
  { name: "end_at", label: "Окончание", type: "datetime-local", hint: "Московское время" },
  {
    name: "registration_deadline",
    label: "Дедлайн регистрации",
    type: "datetime-local",
    hint: "Московское время",
  },
  { name: "location", label: "Место", type: "text" },
  { name: "organizer", label: "Организатор", type: "text" },
  { name: "eligibility", label: "Кто может участвовать", type: "text" },
  { name: "format", label: "Формат", type: "text" },
  {
    name: "registration_url",
    label: "Ссылка на регистрацию",
    type: "url",
    span: true,
    hint: "Только http/https — иначе кнопка на сайте не появится",
  },
  {
    name: "certificate_mentioned_in_source",
    label: "Служебный пропуск упомянут в источнике",
    type: "text",
    span: true,
    hint: "Это не статус пропуска — подтверждать его нужно отдельно",
  },
  {
    name: "summary",
    label: "Краткое описание",
    type: "textarea",
    span: true,
    rows: 4,
    hint: "До 800 символов",
  },
];
