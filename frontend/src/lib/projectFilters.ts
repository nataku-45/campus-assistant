import type { CampusProject } from "../api/types";

const fold = (text: string) => text.trim().toLocaleLowerCase("ru-RU").replace(/ё/g, "е");
const words = (text: string) => text.match(/[\p{L}\p{N}]+/gu) ?? [];
const collator = new Intl.Collator("ru-RU", { numeric: true });
// Generic wording in project titles is not a useful shortcut. Actual options come from the feed.
const stopWords = new Set(words(`для как при над под или это про без через между после перед вокруг который
  которая которые нового новых новой основе использование использованием проект проекта проектов проектной
  развитие разработка создание реализация поддержка совершенствование исследование проведение проведения
  московского московском политеха политехе студентов группа продукт продукта готового изделия система системы
  процессов деятельности управления компьютерная цифровой цифровая технологии технологий комплекс пк`).map(fold));

export interface ProjectFilters {
  query: string;
  category: string;
  keyword: string;
  withApplicationLink: boolean;
}

export const blankProjectFilters: ProjectFilters = { query: "", category: "", keyword: "", withApplicationLink: false };

type Option = { value: string; label: string; count: number };

export function projectFacets(projects: CampusProject[]) {
  const categories = new Map<string, Option>();
  const keywords = new Map<string, Option>();
  let applicationLinks = 0;
  function count(map: Map<string, Option>, label: string) {
    const value = fold(label);
    const found = map.get(value);
    if (found) found.count++;
    else map.set(value, { value, label: label.trim(), count: 1 });
  }
  for (const project of projects) {
    if (project.category?.trim()) count(categories, project.category);
    if (project.application_url?.trim()) applicationLinks++;
    const seen = new Set<string>();
    for (const word of words(project.title)) {
      const key = fold(word);
      if (seen.has(key) || stopWords.has(key) || !/\p{L}/u.test(word)) continue;
      // Include short literal abbreviations like ИИ and 3D, but not ordinary short words.
      if (key.length < 4 && !(key.length >= 2 && word === word.toUpperCase())) continue;
      seen.add(key);
      count(keywords, word);
    }
  }
  const byLabel = (a: Option, b: Option) => collator.compare(a.label, b.label);
  return {
    categories: [...categories.values()].sort(byLabel),
    // Take the most frequent distinctive tokens. Do not duplicate the category filter.
    keywords: [...keywords.values()].filter((o) => o.count >= 2 && o.count < projects.length && !categories.has(o.value))
      .sort((a, b) => b.count - a.count || byLabel(a, b)).slice(0, 14),
    applicationLinks,
  };
}

export function filterProjects(projects: CampusProject[], filters: ProjectFilters): CampusProject[] {
  const query = fold(filters.query);
  return projects.filter((project) =>
    (!filters.category || fold(project.category ?? "") === filters.category) &&
    (!filters.withApplicationLink || Boolean(project.application_url?.trim())) &&
    (!filters.keyword || words(project.title).some((word) => fold(word) === filters.keyword)) &&
    (!query || [project.title, project.description, project.category].some((text) => text && fold(text).includes(query))),
  );
}
