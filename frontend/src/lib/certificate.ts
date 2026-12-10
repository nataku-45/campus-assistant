import type { CertificateStatus } from "../api/types";
import { formatDateTime } from "./date";

export type Tone = "yes" | "no" | "unknown";

export function certificateTone(status: CertificateStatus): Tone {
  if (status === "confirmed_yes") return "yes";
  if (status === "confirmed_no") return "no";
  return "unknown";
}

/** Публичная формулировка статуса справки. «Да» не показываем никогда кроме confirmed_yes. */
export function certificateTitle(status: CertificateStatus): string {
  switch (status) {
    case "confirmed_yes":
      return "Служебный пропуск подтверждён";
    case "confirmed_no":
      return "Организатор подтвердил, что пропуска нет";
    default:
      return "Информация о пропуске не подтверждена";
  }
}

export function certificateShortLabel(status: CertificateStatus): string {
  switch (status) {
    case "confirmed_yes":
      return "Служебный пропуск подтверждён";
    case "confirmed_no":
      return "Пропуска нет";
    default:
      return "Пропуск не подтверждён";
  }
}

export function certificateAdminLabel(status: CertificateStatus): string {
  switch (status) {
    case "confirmed_yes":
      return "Подтверждено: пропуск выдаётся";
    case "confirmed_no":
      return "Подтверждено: пропуска нет";
    default:
      return "Не подтверждено";
  }
}

export function certificateVerifiedText(verifiedAt: string | null): string {
  if (!verifiedAt) return "Дата проверки не указана";
  const formatted = formatDateTime(verifiedAt);
  return formatted ? `Проверено: ${formatted}` : "Дата проверки не указана";
}
