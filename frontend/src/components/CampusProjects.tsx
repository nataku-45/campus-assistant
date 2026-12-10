import { useMemo, useState } from "react";
import { api } from "../api/client";
import type { CampusProject } from "../api/types";
import { useAsync } from "../hooks/useAsync";
import { blankProjectFilters, filterProjects, projectFacets } from "../lib/projectFilters";
import type { ProjectFilters } from "../lib/projectFilters";
import { CardSkeletons, EmptyState, ErrorState } from "./PageState";
import { SelectMenu } from "./SelectMenu";
import { ExternalLinkIcon, SearchIcon } from "./icons";

const PAGE_SIZE = 24;
const NO_PROJECTS: CampusProject[] = [];

export function CampusProjects() {
  const [filters, setFilters] = useState(blankProjectFilters);
  const [visible, setVisible] = useState(PAGE_SIZE);
  const results = useAsync(() => api.projects(), [], { refreshMs: 60_000 });
  const all = results.data ?? NO_PROJECTS;
  const facets = useMemo(() => projectFacets(all), [all]);
  const projects = useMemo(() => filterProjects(all, filters), [all, filters]);
  const active = Boolean(filters.query.trim() || filters.category || filters.keyword || filters.withApplicationLink);
  function update(change: Partial<ProjectFilters>) {
    setFilters((previous) => ({ ...previous, ...change }));
    setVisible(PAGE_SIZE);
  }
  function reset() {
    setFilters(blankProjectFilters);
    setVisible(PAGE_SIZE);
  }

  return (
    <section aria-labelledby="community-projects-heading">
      <header className="community-content-head">
        <div>
          <h2 id="community-projects-heading">Проекты Мосполитеха</h2>
          <p className="section-note">
            Проекты из действующей витрины университета. Сроки и возможность присоединиться уточняйте в карточке проекта.
          </p>
        </div>
      </header>
      <form className="catalog-toolbar community-toolbar project-filters" role="search" aria-label="Поиск и фильтры проектов"
        onSubmit={(event) => event.preventDefault()}>
        <label className="project-field" htmlFor="projects-search">Поиск по проектам
          <span className="community-search-field"><SearchIcon size={16} />
            <input id="projects-search" className="input" type="search" placeholder="Название, описание или направление"
              maxLength={120} value={filters.query} onChange={(event) => update({ query: event.target.value })} />
          </span>
        </label>
        <label className="project-field" htmlFor="projects-category">Направление
          <SelectMenu id="projects-category" ariaLabel="Направление" value={filters.category} onChange={(value) => update({ category: value })}
            options={[
              { value: "", label: "Все направления" },
              ...(filters.category && !facets.categories.some(({ value }) => value === filters.category)
                ? [{ value: filters.category, label: `${filters.category} (0)` }] : []),
              ...facets.categories.map(({ value, label, count }) => ({ value, label: `${label} (${count})` })),
            ]} />
        </label>
        {(facets.keywords.length > 0 || filters.keyword) && <label className="project-field" htmlFor="projects-keyword">Слово в названии
          <SelectMenu id="projects-keyword" ariaLabel="Слово в названии" value={filters.keyword} onChange={(value) => update({ keyword: value })}
            options={[
              { value: "", label: "Любое слово" },
              ...(filters.keyword && !facets.keywords.some(({ value }) => value === filters.keyword)
                ? [{ value: filters.keyword, label: filters.keyword }] : []),
              ...facets.keywords.map(({ value, label, count }) => ({ value, label: `${label} (${count})` })),
            ]} />
        </label>}
        <div className="project-filter-actions">
          {((facets.applicationLinks > 0 && facets.applicationLinks < all.length) || filters.withApplicationLink) &&
            <label className="project-link-filter"><input type="checkbox" checked={filters.withApplicationLink}
              onChange={(event) => update({ withApplicationLink: event.target.checked })} /> Есть ссылка на заявку</label>}
          {(active || filters.query.length > 0) && <button type="button" className="btn btn-sm btn-ghost" onClick={reset}>Сбросить фильтры</button>}
        </div>
      </form>
      {results.loading ? <CardSkeletons count={6} /> : results.error ? (
        <ErrorState message={results.error.message} onRetry={results.reload} />
      ) : projects.length === 0 ? (
        <EmptyState title={all.length ? "Нет подходящих проектов" : "Проекты пока не загружены"}>
          {all.length ? "Измените запрос или сбросьте фильтры, чтобы увидеть все проекты." : "Карточки появятся после загрузки каталога Мосполитеха."}
        </EmptyState>
      ) : (
        <>
          <p className="catalog-result-note" role="status">{active ? `Найдено проектов: ${projects.length} из ${all.length}` : `Всего проектов: ${all.length}`}</p>
          <div className="org-grid">
            {projects.slice(0, visible).map((project) => (
              <article className="org-card" key={project.id} data-tone="amber">
                <div className="org-card-head">
                  <span className="badge badge-soft">{project.category ?? "Проект Мосполитеха"}</span>
                </div>
                <h3 className="org-card-title">{project.title}</h3>
                {project.description ? <p className="org-card-description">{project.description}</p> : null}
                <div className="org-links">
                  <a className="org-link org-link-emphasis" href={project.source_url} target="_blank" rel="noopener noreferrer">
                    Карточка проекта <ExternalLinkIcon size={13} />
                  </a>
                  {project.application_url ? (
                    <a className="org-link" href={project.application_url} target="_blank" rel="noopener noreferrer">
                      Как подать заявку <ExternalLinkIcon size={13} />
                    </a>
                  ) : null}
                </div>
              </article>
            ))}
          </div>
          {visible < projects.length ? (
            <button type="button" className="btn community-more" onClick={() => setVisible((count) => count + PAGE_SIZE)}>
              Показать ещё
            </button>
          ) : null}
        </>
      )}
    </section>
  );
}
