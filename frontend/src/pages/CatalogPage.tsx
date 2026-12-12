import { useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { Event, EventScope } from "../api/types";
import { EventCard } from "../components/EventCard";
import { SearchIcon } from "../components/icons";
import { CardSkeletons, ErrorState } from "../components/PageState";
import { useAsync } from "../hooks/useAsync";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { SelectMenu } from "../components/SelectMenu";
import { dayAdd, dayKey, mondayOf, todayInMoscow, weekdayIndex } from "../lib/date";

type CatalogScope = EventScope | "all";
type Period = "" | "week" | "weekend";
const SCOPES = { campus: "Мосполитех", city: "Москва", all: "Все события" } as const;
const TITLES = { campus: "События Мосполитеха", city: "Что происходит в Москве", all: "Все мероприятия" };

export function CatalogPage() {
  useDocumentTitle("Афиша");
  const [params, setParams] = useSearchParams();
  const rawScope = params.get("scope");
  const scope: CatalogScope = rawScope === "city" || rawScope === "all" ? rawScope : "campus";
  const query = params.get("q") ?? "";
  const category = params.get("category") ?? "";
  const rawPeriod = params.get("period");
  const period: Period = rawPeriod === "week" || rawPeriod === "weekend" ? rawPeriod : "";
  const [input, setInput] = useState(query);
  useEffect(() => setInput(query), [query]);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next);
  }

  function applySearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    update({ q: input.trim() });
  }

  function clear() {
    setInput("");
    update({ q: "", category: "", period: "" });
  }

  return (
    <>
      <header className="page-header">
        <div className="page-title-block">
          <span className="page-eyebrow">Афиша</span>
          <h1>{TITLES[scope]}</h1>
          <p className="page-subtitle">Найдите событие по названию, месту или интересам. Условия участия уточняйте в первоисточнике.</p>
        </div>
      </header>

      <div className="tabs catalog-scope" role="group" aria-label="Разделы афиши">
        {(Object.keys(SCOPES) as CatalogScope[]).map((value) =>
          <button key={value} type="button" className="chip" aria-pressed={scope === value}
            onClick={() => update({ scope: value === "campus" ? "" : value })}>{SCOPES[value]}</button>
        )}
        <Link to="/organizations?tab=projects" className="catalog-projects-link">Проекты Мосполитеха</Link>
      </div>

      <CatalogResults scope={scope} query={query} category={category} period={period} update={update} clear={clear}>
        <form className="catalog-search" role="search" onSubmit={applySearch}>
          <label className="visually-hidden" htmlFor="catalog-search-input">Поиск по афише</label>
          <div className="catalog-search-field">
            <SearchIcon size={16} aria-hidden="true" />
            <input id="catalog-search-input" className="input" type="search" placeholder="Название, место, описание"
              maxLength={120} value={input} onChange={(event) => setInput(event.target.value)} />
          </div>
          <button type="submit" className="btn btn-primary">Найти</button>
        </form>

      </CatalogResults>
    </>
  );
}

function CatalogResults({ scope, query, category, period, update, clear, children }: {
  scope: CatalogScope; query: string; category: string; period: Period;
  update: (changes: Record<string, string>) => void; clear: () => void; children: ReactNode;
}) {
  const today = todayInMoscow();
  const sunday = dayAdd(mondayOf(today), 6);
  const from = dayKey(period === "weekend" && weekdayIndex(today) < 5 ? dayAdd(sunday, -1) : today);
  const to = dayKey(period ? sunday : dayAdd(today, 16 * 7 - 1));
  const request = { from, to, scope: scope === "all" ? undefined : scope, q: query, category,
    include_undated: scope !== "city" && !period, upcoming: !query };
  const requestKey = JSON.stringify(request);
  const results = useAsync(async () => ({ key: requestKey, page: await api.eventsPage(request) }), [requestKey]);
  const [paging, setPaging] = useState<{
    key: string; items: Event[]; offset: number; total: number; loading: boolean; error: string;
  } | null>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => {
    setPaging(null);
    return () => {
      controller.current?.abort();
      controller.current = null;
    };
  }, [requestKey]);

  const first = results.data?.key === requestKey ? results.data.page : null;
  const current = paging?.key === requestKey ? paging : null;
  const visible = [...new Map([...(first?.items ?? []), ...(current?.items ?? [])].map((event) => [event.id, event])).values()];
  const count = current?.total ?? first?.total ?? 0;
  const offset = current?.offset ?? first?.items.length ?? 0;
  const loading = results.loading || (!first && !results.error);
  const categories = [...new Set([...(scope === "campus" ? [] : ["Концерты", "МЧС"]),
    ...(first?.categories ?? []), ...(category ? [category] : [])])];
  const hasFilters = Boolean(query || category || period);

  async function loadMore() {
    if (controller.current) return;
    const pending = new AbortController();
    controller.current = pending;
    const loadingPage = { key: requestKey, items: current?.items ?? [], offset, total: count, loading: true, error: "" };
    setPaging(loadingPage);
    try {
      const page = await api.eventsPage({ ...request, offset }, pending.signal);
      if (pending.signal.aborted) return;
      setPaging({ ...loadingPage, items: [...loadingPage.items, ...page.items],
        offset: page.items.length ? offset + page.items.length : page.total, total: page.total, loading: false });
    } catch (error) {
      if (!pending.signal.aborted) setPaging({ ...loadingPage, loading: false,
        error: error instanceof Error ? error.message : "Не удалось загрузить события." });
    } finally {
      if (controller.current === pending) controller.current = null;
    }
  }

  return (
    <>
      <div className="catalog-toolbar">
        {children}
        <div className="catalog-filters">
        <label>Когда
          <SelectMenu ariaLabel="Когда" value={period} onChange={(value) => update({ period: value })}
            options={[{ value: "", label: "Ближайшие" }, { value: "week", label: "На этой неделе" }, { value: "weekend", label: "В эти выходные" }]} />
        </label>
        <label>Категория
          <SelectMenu ariaLabel="Категория" value={category} onChange={(value) => update({ category: value })}
            options={[{ value: "", label: "Все категории" }, ...categories.map((value) => ({ value, label: value }))]} />
        </label>
        {hasFilters && <button type="button" className="btn btn-ghost" onClick={clear}>Сбросить фильтры</button>}
        </div>
      </div>

      <p className="catalog-result-note" role="status">
        {loading ? "Загружаем афишу…" : results.error ? "Афиша недоступна" :
          `Показано ${visible.length} из ${count}`}
      </p>
      {loading ? <CardSkeletons count={6} /> : results.error ? (
        <ErrorState message={results.error.message} onRetry={results.reload} />
      ) : visible.length === 0 ? (
        <div className="page-state">
          <h2>{hasFilters ? "Ничего не найдено" : "Ближайших анонсов пока нет"}</h2>
          <p>{hasFilters ? "Попробуйте изменить запрос, период или категорию." : "Новые события появятся после обновления афиши."}</p>
        </div>
      ) : (
        <>
          <div className="event-grid">{visible.map((event) => <EventCard key={event.id} event={event} />)}</div>
          {current?.error && <p className="catalog-result-note" role="alert">{current.error}</p>}
          {offset < count && (
            <button type="button" className="btn catalog-more" disabled={current?.loading} onClick={() => void loadMore()}>
              {current?.loading ? "Загружаем…" : current?.error ? "Повторить загрузку" : "Показать ещё"}
            </button>
          )}
        </>
      )}
    </>
  );
}
