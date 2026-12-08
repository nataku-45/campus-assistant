import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";

export interface AsyncResult<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

/**
 * Небольшая обёртка над загрузкой данных: состояния loading/error/data
 * и явный reload для кнопки «Повторить».
 */
export function useAsync<T>(
  loader: () => Promise<T>,
  deps: ReadonlyArray<unknown>,
  options: { enabled?: boolean; refreshMs?: number } = {},
): AsyncResult<T> {
  const enabled = options.enabled ?? true;
  const [version, setVersion] = useState(0);
  const [state, setState] = useState<{ data: T | null; error: ApiError | null; loading: boolean }>({
    data: null,
    error: null,
    loading: enabled,
  });

  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  useEffect(() => {
    if (!enabled) {
      setState({ data: null, error: null, loading: false });
      return;
    }
    let cancelled = false;
    let running = false;
    const load = async (background: boolean) => {
      if (running) return;
      running = true;
      if (!background) setState({ data: null, error: null, loading: true });
      try {
        const data = await loaderRef.current();
        if (!cancelled) setState({ data, error: null, loading: false });
      } catch (error) {
        if (cancelled) return;
        const apiError = error instanceof ApiError
          ? error
          : new ApiError(0, "Неизвестная ошибка. Попробуйте повторить запрос.");
        setState((prev) => background && prev.data !== null
          ? prev
          : { data: null, error: apiError, loading: false });
      } finally {
        running = false;
      }
    };
    void load(false);
    const refresh = () => {
      if (document.visibilityState === "visible") void load(true);
    };
    const timer = options.refreshMs ? window.setInterval(refresh, options.refreshMs) : undefined;
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
    // Набор зависимостей задаётся вызывающим кодом.
  }, [...deps, enabled, version, options.refreshMs]);

  const reload = useCallback(() => setVersion((value) => value + 1), []);

  return { ...state, reload };
}
