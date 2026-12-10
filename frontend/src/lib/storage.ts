/* ---------------------------------------------------------------------------
   localStorage: выбранная группа и избранное. Только этот браузер.
--------------------------------------------------------------------------- */

const GROUP_KEY = "ca.group";
const FAVORITES_KEY = "ca.favorites";
const THEME_KEY = "ca.theme";
const WINTER_KEY = "ca.winter";

export const THEMES = [
  { id: "light", label: "Светлая", color: "#f4f2f8", accent: "#6c4cf1" },
  { id: "plum", label: "Слива", color: "#24203a", accent: "#dcc6e0" },
  { id: "navy", label: "Полночь", color: "#172438", accent: "#89c4f4" },
  { id: "graphite", label: "Графит", color: "#27252b", accent: "#f5d76e" },
] as const;
export type Theme = typeof THEMES[number]["id"];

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

export function readTheme(): Theme {
  const saved = safeRead(THEME_KEY);
  return THEMES.find(({ id }) => id === saved)?.id ?? THEMES[0].id;
}

export function setTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute(
    "content", THEMES.find(({ id }) => theme === id)!.color,
  );
  safeWrite(THEME_KEY, theme);
}

export function readWinterDecor(): boolean {
  const saved = safeRead(WINTER_KEY);
  if (saved !== null) return saved === "on";
  const month = new Intl.DateTimeFormat("en", { timeZone: "Europe/Moscow", month: "numeric" }).format();
  return month === "12" || month === "1";
}

export function applyWinterDecor(enabled: boolean): void {
  document.documentElement.toggleAttribute("data-winter", enabled);
}

export function setWinterDecor(enabled: boolean): void {
  applyWinterDecor(enabled);
  safeWrite(WINTER_KEY, enabled ? "on" : "off");
}

export const STORAGE_KEYS = { group: GROUP_KEY, favorites: FAVORITES_KEY } as const;
