/* ---------------------------------------------------------------------------
   localStorage: выбранная группа и избранное. Только этот браузер.
--------------------------------------------------------------------------- */

const GROUP_KEY = "ca.group";
const FAVORITES_KEY = "ca.favorites";

function safeRead(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function safeWrite(key: string, value: string | null): void {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    /* приватный режим — молча живём без сохранения */
  }
}

export function readStoredGroupId(): string | null {
  const value = safeRead(GROUP_KEY);
  return value && value.trim() ? value : null;
}

export function storeGroupId(groupId: string | null): void {
  safeWrite(GROUP_KEY, groupId);
}

export function readFavorites(): string[] {
  const raw = safeRead(FAVORITES_KEY);
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is string => typeof item === "string");
  } catch {
    return [];
  }
}

export function writeFavorites(ids: string[]): void {
  safeWrite(FAVORITES_KEY, JSON.stringify(Array.from(new Set(ids))));
}

export const STORAGE_KEYS = { group: GROUP_KEY, favorites: FAVORITES_KEY } as const;
