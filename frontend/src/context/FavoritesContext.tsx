import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { readFavorites, writeFavorites } from "../lib/storage";

interface FavoritesContextValue {
  ids: string[];
  isFavorite: (eventId: string) => boolean;
  toggle: (eventId: string) => void;
  remove: (eventId: string) => void;
  clear: () => void;
}

const FavoritesContext = createContext<FavoritesContextValue | null>(null);

export function FavoritesProvider({ children }: { children: ReactNode }) {
  const [ids, setIds] = useState<string[]>(() => readFavorites());

  const update = useCallback((updater: (prev: string[]) => string[]) => {
    setIds((prev) => {
      const next = updater(prev);
      writeFavorites(next);
      return next;
    });
  }, []);

  const toggle = useCallback(
    (eventId: string) => {
      update((prev) =>
        prev.includes(eventId) ? prev.filter((id) => id !== eventId) : [...prev, eventId],
      );
    },
    [update],
  );

  const remove = useCallback(
    (eventId: string) => {
      update((prev) => prev.filter((id) => id !== eventId));
    },
    [update],
  );

  const clear = useCallback(() => update(() => []), [update]);

  const value = useMemo<FavoritesContextValue>(
    () => ({
      ids,
      isFavorite: (eventId: string) => ids.includes(eventId),
      toggle,
      remove,
      clear,
    }),
    [ids, toggle, remove, clear],
  );

  return <FavoritesContext.Provider value={value}>{children}</FavoritesContext.Provider>;
}

export function useFavorites(): FavoritesContextValue {
  const context = useContext(FavoritesContext);
  if (!context) throw new Error("useFavorites должен использоваться внутри FavoritesProvider");
  return context;
}
