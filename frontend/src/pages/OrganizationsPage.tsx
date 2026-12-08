import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { Organization, Partner } from "../api/types";
import { CampusProjects } from "../components/CampusProjects";
import { BuildingIcon, ExternalLinkIcon, ListIcon, SearchIcon } from "../components/icons";
import { CardSkeletons, EmptyState, ErrorState } from "../components/PageState";
import { useAsync } from "../hooks/useAsync";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { dayFromIso, formatLongDate } from "../lib/date";

const CATEGORIES = [
  { value: "общественная", label: "Общественное", tone: "sage" },
  { value: "творческая", label: "Творческое", tone: "lilac" },
  { value: "спортивная", label: "Спортивное", tone: "amber" },
  { value: "научная", label: "Научное", tone: "blue" },
] as const;

const SECTIONS = [
  { value: "organizations", title: "Объединения", detail: "Клубы и студенческие команды", tone: "sage", Icon: BuildingIcon },
  { value: "projects", title: "Проекты Мосполитеха", detail: "Действующая витрина университета", tone: "amber", Icon: ListIcon },
  { value: "partners", title: "Внешние проекты", detail: "Возможности от партнёров", tone: "lilac", Icon: ExternalLinkIcon },
] as const;

type Tab = (typeof SECTIONS)[number]["value"];

function pluralEvents(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return "событие";
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return "события";
  return "событий";
}

function verifiedDate(items: (Organization | Partner)[]): string | null {
  const iso = items.find((item) => item.verified_at)?.verified_at;
  const day = iso ? dayFromIso(iso) : null;
  return day ? formatLongDate(day) : null;
}

function CommunityArt() {
  return (
    <svg className="community-art" viewBox="0 0 370 205" fill="none" aria-hidden="true" focusable="false">
      <g stroke="currentColor" strokeWidth="1" opacity=".43">
        <path d="M59 206v-94a102 102 0 0 1 204 0v94M76 206v-94a85 85 0 0 1 170 0v94M93 206v-94a68 68 0 0 1 136 0v94M110 206v-94a51 51 0 0 1 102 0v94" />
        <path d="M279 206v-65a39 39 0 0 1 78 0v65M295 206v-65a23 23 0 0 1 46 0v65M0 187h370M0 198h370" />
        <circle cx="288" cy="51" r="19" />
      </g>
      <g stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" strokeLinejoin="round">
        <path d="M195 204c27-53 58-60 88-104M218 166c-3-21-5-33-16-41 0 18 1 33 16 41ZM235 149c19-4 34-8 42-22-18 0-31 5-42 22ZM252 131c-5-12-1-26 8-38 4 15 1 29-8 38ZM268 119c15-3 28-8 35-22-14 1-26 6-35 22ZM236 149c-9-11-14-22-11-34 11 10 16 21 11 34Z" />
      </g>
    </svg>
  );
}

export function OrganizationsPage() {
  useDocumentTitle("Сообщество");
  const [searchParams] = useSearchParams();
  const activeTab = searchParams.get("tab");
  const tab: Tab = activeTab === "projects" || activeTab === "partners" ? activeTab : "organizations";

  return (
    <div className="community-page">
      <header className="community-hero">
        <div className="community-hero-copy">
          <span className="community-kicker">Жизнь кампуса</span>
          <h1>Сообщество</h1>
          <p>Студенческие объединения, проекты Мосполитеха и возможности от партнёров.</p>
        </div>
        <CommunityArt />
      </header>

      <nav className="community-sections" aria-label="Разделы сообщества">
        {SECTIONS.map(({ value, title, detail, tone, Icon }) => (
          <Link
            key={value}
            className="community-section-link"
            data-tone={tone}
            aria-current={tab === value ? "page" : undefined}
            to={value === "organizations" ? "/organizations" : `/organizations?tab=${value}`}
          >
            <span className="community-section-icon"><Icon size={19} /></span>
            <span className="community-section-text">
              <strong>{title}</strong>
              <span>{detail}</span>
            </span>
          </Link>
        ))}
      </nav>

      <div className="community-content">
        <div hidden={tab !== "organizations"}>
          <OrganizationCatalog active={tab === "organizations"} />
        </div>
        {tab === "projects" ? <CampusProjects /> : null}
        {tab === "partners" ? <PartnerCatalog /> : null}
      </div>
    </div>
  );
}

function OrganizationCatalog({ active }: { active: boolean }) {
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const results = useAsync(
    () => api.organizations({ q: query || undefined, category: category || undefined }),
    [query, category],
    { enabled: active },
  );
  const organizations = results.data ?? [];
  const verifiedAt = verifiedDate(organizations);
  const sourceUrl = organizations.find((item) => item.source_url)?.source_url;
  const hasFilters = Boolean(query || category);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery(input.trim());
  }

  function resetFilters() {
    setInput("");
    setQuery("");
    setCategory("");
  }

  return (
    <section aria-labelledby="community-org-heading">
      <header className="community-content-head">
        <div>
          <h2 id="community-org-heading">Объединения</h2>
          <p className="section-note">Найдите клуб или команду по интересам и узнайте, как вступить.</p>
        </div>
        {sourceUrl ? <a className="community-source" href={sourceUrl} target="_blank" rel="noopener noreferrer">
          Официальный каталог <ExternalLinkIcon size={14} />
        </a> : null}
      </header>
      <div className="catalog-toolbar community-toolbar">
        <form className="catalog-search community-search" role="search" onSubmit={submitSearch}>
          <label className="visually-hidden" htmlFor="organizations-search-input">Поиск по объединениям</label>
          <div className="community-search-field">
            <SearchIcon size={17} />
            <input id="organizations-search-input" className="input" type="search"
              placeholder="Название или описание объединения" maxLength={120} value={input}
              onChange={(event) => setInput(event.target.value)} />
          </div>
          <button type="submit" className="btn btn-primary">Найти</button>
          {hasFilters ? <button type="button" className="btn btn-ghost community-clear" onClick={resetFilters}>Сбросить</button> : null}
        </form>
        <div className="chips" role="group" aria-label="Направление деятельности">
          <button type="button" className="chip" aria-pressed={!category} onClick={() => setCategory("")}>Все направления</button>
          {CATEGORIES.map(({ value, label, tone }) => (
            <button key={value} type="button" className="chip community-filter" data-tone={tone}
              aria-pressed={category === value} onClick={() => setCategory(value)}>{label}</button>
          ))}
        </div>
      </div>
      <p className="catalog-result-note" role="status">
        {results.loading ? "Загружаем объединения…" : results.error
          ? "Каталог объединений недоступен"
          : `Найдено объединений: ${organizations.length}${verifiedAt ? ` · проверено ${verifiedAt}` : ""}`}
      </p>
      {results.loading ? <CardSkeletons count={6} /> : results.error ? (
        <ErrorState message={results.error.message} onRetry={results.reload} />
      ) : organizations.length === 0 ? (
        <div className="page-state">
          <h2>{hasFilters ? "Ничего не найдено" : "Список объединений пока пуст"}</h2>
          <p>{hasFilters ? "Попробуйте другой запрос или снимите фильтр по направлению." : "Карточки появятся после загрузки официального каталога."}</p>
          {hasFilters ? <button type="button" className="btn btn-primary" onClick={resetFilters}>Сбросить фильтры</button> : null}
        </div>
      ) : (
        <>
          <div className="org-grid">
            {organizations.map((organization) => <OrganizationCard key={organization.id} organization={organization} />)}
          </div>
          <p className="org-disclaimer">
            Набор в объединения не всегда открыт: сроки и условия ищите в разделе «Как вступить».
            Если нужного объединения нет в списке, уточните в ОСО или «Афише внеучебки».
          </p>
        </>
      )}
    </section>
  );
}

function OrganizationCard({ organization }: { organization: Organization }) {
  const category = CATEGORIES.find(({ value }) => value === organization.category);
  return (
    <article className="org-card" data-tone={category?.tone ?? "sage"}>
      <div className="org-card-head">
        <span className="badge badge-soft">{category?.label ?? organization.category ?? "Объединение"}</span>
        {organization.events_count > 0 ? (
          <Link className="org-events-link" to={`/catalog?q=${encodeURIComponent(organization.name)}`}>
            {organization.events_count} {pluralEvents(organization.events_count)}
          </Link>
        ) : null}
      </div>
      <h3 className="org-card-title">{organization.name}</h3>
      {organization.description ? <p className="org-card-description">{organization.description}</p> : null}
      {organization.join_info ? (
        <details className="org-join">
          <summary>Как вступить</summary>
          <p>{organization.join_info}</p>
        </details>
      ) : null}
      {organization.contact_url || organization.telegram_url ? (
        <div className="org-links">
          {organization.contact_url ? <a className="org-link" href={organization.contact_url} target="_blank" rel="noopener noreferrer">
            ВКонтакте <ExternalLinkIcon size={13} />
          </a> : null}
          {organization.telegram_url ? <a className="org-link" href={organization.telegram_url} target="_blank" rel="noopener noreferrer">
            Telegram <ExternalLinkIcon size={13} />
          </a> : null}
        </div>
      ) : null}
    </article>
  );
}

function PartnerCatalog() {
  const results = useAsync(() => api.partners(), []);
  const partners = results.data ?? [];
  const verifiedAt = verifiedDate(partners);
  return (
    <section aria-labelledby="community-partners-heading">
      <header className="community-content-head">
        <div>
          <h2 id="community-partners-heading">Внешние проекты</h2>
          <p className="section-note">Инициативы партнёров и сообщества за пределами университета.</p>
        </div>
      </header>
      {results.loading ? <CardSkeletons count={6} /> : results.error ? (
        <ErrorState message={results.error.message} onRetry={results.reload} />
      ) : partners.length === 0 ? (
        <EmptyState title="Список партнёров пока пуст">Карточки появятся после загрузки каталога.</EmptyState>
      ) : (
        <>
          <p className="catalog-result-note" role="status">
            Проектов и партнёров: {partners.length}{verifiedAt ? ` · проверено ${verifiedAt}` : ""}
          </p>
          <div className="partner-grid">
            {partners.map((partner) => (
              <article className="partner-card" key={partner.id} data-tone="lilac">
                <div className="org-card-head">
                  <span className="badge badge-soft">{partner.role ?? "Внешний проект"}</span>
                </div>
                <h3 className="partner-title">{partner.name}</h3>
                {partner.is_broken ? (
                  <p className="partner-broken" role="note">{partner.status}</p>
                ) : partner.url ? (
                  <a className="org-link partner-link" href={partner.url} target="_blank" rel="noopener noreferrer">
                    Открыть сообщество <ExternalLinkIcon size={13} />
                  </a>
                ) : (
                  <p className="partner-broken">Ссылка не указана</p>
                )}
              </article>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
