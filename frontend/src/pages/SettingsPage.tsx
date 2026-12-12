import { useId, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { GroupSelect } from "../components/GroupSelect";
import { ErrorState } from "../components/PageState";
import { useFavorites } from "../context/FavoritesContext";
import { useGroups } from "../context/GroupContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { readEffects, readTheme, setEffects, setTheme, THEMES } from "../lib/storage";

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
  const [theme, selectTheme] = useState(readTheme);
  const [effects, selectEffects] = useState(readEffects);

  return (
    <>
      <header className="page-header">
        <div className="page-title-block">
          <h1>Настройки</h1>
          <p className="page-subtitle">Группа, избранное и оформление сохраняются в этом браузере.</p>
        </div>
      </header>
      {error && <div className="settings-error">
        <ErrorState title="Не удалось загрузить группы" message={error.message} onRetry={reload} />
      </div>}
      <div className="settings-grid">
        <SettingsSection title="Оформление" description="Палитра интерфейса. Эффекты можно отключить для скорости.">
          <div className="settings-themes" role="group" aria-label="Цветовая тема">
            {THEMES.map(({ id, label, color, accent }) => (
              <button type="button" className="btn" key={id} aria-pressed={theme === id}
                onClick={() => { selectTheme(id); setTheme(id); }}>
                <span aria-hidden="true" style={{ backgroundColor: color, borderColor: accent, color: accent }}>Aa</span>
                {label}
              </button>
            ))}
          </div>
          <label className="settings-winter">
            <input type="checkbox" checked={effects} onChange={(event) => {
              selectEffects(event.target.checked);
              setEffects(event.target.checked);
            }} />
            Эффекты и анимации
          </label>
        </SettingsSection>
        <SettingsSection title="Приложение" description="Установите «Внеучебку» на телефон: Android — APK, iPhone — с экрана «Домой».">
          <a className="btn" href="/downloads/vneuchebka-android.apk" download>Скачать для Android</a>
          <p className="settings-hint">На iPhone: Safari → «Поделиться» → «На экран „Домой“». <Link to="/download">Подробнее</Link></p>
        </SettingsSection>
        <SettingsSection title="Обратная связь" description="2 минуты, 7 вопросов — поможет сделать сервис лучше.">
          <a className="btn" href="https://forms.yandex.ru/u/6b0eb6bf1f1eb559707d7ef5" target="_blank" rel="noopener noreferrer">Оставить отзыв</a>
        </SettingsSection>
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
