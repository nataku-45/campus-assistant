import { useId } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { GroupSelect } from "../components/GroupSelect";
import { ErrorState } from "../components/PageState";
import { useFavorites } from "../context/FavoritesContext";
import { useGroups } from "../context/GroupContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

/** A new section supplies its own description and controls without changing the layout. */
function SettingsSection({ title, description, children }: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  const headingId = useId();
  return (
    <section className="settings-card" aria-labelledby={headingId}>
      <div><h2 id={headingId}>{title}</h2><p>{description}</p></div>
      <div className="settings-actions">{children}</div>
    </section>
  );
}

export function SettingsPage() {
  useDocumentTitle("Настройки");
  const { error, reload } = useGroups();
  const { ids } = useFavorites();

  return (
    <>
      <header className="page-header">
        <div className="page-title-block">
          <h1>Настройки</h1>
          <p className="page-subtitle">Группа и избранное сохраняются в этом браузере.</p>
        </div>
      </header>
      {error && <div className="settings-error">
        <ErrorState title="Не удалось загрузить группы" message={error.message} onRetry={reload} />
      </div>}
      <div className="settings-grid">
        <SettingsSection title="Учебная группа" description="Для расписания пар и подбора мероприятий.">
          <GroupSelect />
        </SettingsSection>
        <SettingsSection title="Избранное" description={ids.length ? `Сохранено мероприятий: ${ids.length}.` : "Пока нет сохранённых мероприятий."}>
          <Link className="btn btn-sm" to="/favorites">Открыть избранное</Link>
        </SettingsSection>
      </div>
    </>
  );
}
