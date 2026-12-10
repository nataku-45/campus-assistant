/* Человеческие подписи для confidence_flags редактора. */

const FIELD_LABELS: Record<string, string> = {
  title: "название",
  start_at: "время начала",
  end_at: "время окончания",
  registration_deadline: "дедлайн регистрации",
  location: "место",
  organizer: "организатор",
  eligibility: "условия участия",
  format: "формат",
  registration_url: "ссылка на регистрацию",
  certificate_mentioned_in_source: "упоминание пропуска",
  summary: "краткое описание",
};

export function humanizeFlag(flag: string): string {
  if (flag.startsWith("missing:")) {
    const field = flag.slice("missing:".length);
    return `Не найдено: ${FIELD_LABELS[field] ?? field}`;
  }
  if (flag.startsWith("low_confidence:")) {
    const field = flag.slice("low_confidence:".length);
    return `Низкая уверенность: ${FIELD_LABELS[field] ?? field}`;
  }

  switch (flag) {
    case "ai_unavailable":
      return "ИИ недоступен — заполните поля вручную";
    case "needs_review":
      return "Требуется проверка редактора";
    case "relative_date":
      return "В источнике относительная дата";
    case "ambiguous_date":
      return "Дата в источнике неоднозначна";
    case "date_in_past":
      return "Дата в источнике уже прошла";
    case "image_only":
      return "Данные только из афиши";
    case "text_too_short":
      return "Слишком короткий исходный текст";
    case "duplicate":
    case "deduplicated":
      return "Похожий черновик уже был";
    case "certificate_mentioned":
      return "В источнике упомянут служебный пропуск — нужна проверка";
    default:
      return flag.replace(/_/g, " ");
  }
}

export function isDangerFlag(flag: string): boolean {
  return flag === "date_in_past" || flag.startsWith("missing:");
}
