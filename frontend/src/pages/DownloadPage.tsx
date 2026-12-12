import { Link } from "react-router-dom";
import { LogoMark } from "../components/Logo";
import { AndroidLogo, AppleLogo, DownloadIcon } from "../components/PlatformIcons";
import { ChevronRightIcon } from "../components/icons";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import "../styles/download.css";

const APK_URL = "/downloads/vneuchebka-android.apk";

export function DownloadPage() {
  useDocumentTitle("Приложение");
  return (
    <div className="download-page">
      <header className="download-hero">
        <div className="download-hero-copy">
          <span className="calendar-kicker">внеучебка · в кармане</span>
          <h1>Приложение для телефона</h1>
          <p>Расписание, события и карта корпусов — всегда под рукой. Пока Android и PWA, iOS на подходе.</p>
        </div>
        <div className="download-hero-mark" aria-hidden="true">
          <LogoMark size={104} />
        </div>
      </header>

      <div className="download-grid">
        <article className="download-card is-android">
          <div className="download-card-head">
            <span className="download-platform"><AndroidLogo size={30} /> Android</span>
            <span className="download-status is-ready">Доступно</span>
          </div>
          <h2>APK для Android</h2>
          <p>Отдельное приложение с тем же интерфейсом: календарь, афиша, сообщества и карта. Android 8.0 и новее.</p>
          <dl className="download-facts">
            <div><dt>Версия</dt><dd>1.0.2</dd></div>
            <div><dt>Размер</dt><dd>~29 КБ</dd></div>
            <div><dt>Обновления</dt><dd>с сайта</dd></div>
          </dl>
          <a className="btn btn-primary download-cta" href={APK_URL} download>
            <DownloadIcon size={18} /> Скачать APK
          </a>
          <p className="download-note">При установке разрешите установку из браузера. Подпись тестовая, для магазина нужен релизный ключ.</p>
        </article>

        <article className="download-card is-ios">
          <div className="download-card-head">
            <span className="download-platform"><AppleLogo size={30} /> iOS</span>
            <span className="download-status is-soon">Скоро</span>
          </div>
          <h2>Приложение для iPhone</h2>
          <p>Готовим сборку для App Store. Пока «Внеучебку» можно установить как веб-приложение — выглядит и работает как обычное приложение.</p>
          <ol className="download-steps">
            <li>Откройте сайт в Safari</li>
            <li>Нажмите «Поделиться»</li>
            <li>Выберите «На экран „Домой“»</li>
          </ol>
          <span className="btn download-cta is-disabled" aria-disabled="true">Скоро в App Store</span>
          <p className="download-note">Установка через Safari уже доступна — иконка появится на главном экране.</p>
        </article>
      </div>

      <section className="download-about">
        <h2>Что внутри</h2>
        <ul>
          <li>Пары и события на одной сетке</li>
          <li>Афиша Мосполитеха и Москвы</li>
          <li>Карта корпусов с поиском аудиторий</li>
          <li>Избранное и проверка накладок</li>
        </ul>
        <Link className="download-back" to="/calendar">Открыть календарь <ChevronRightIcon size={16} /></Link>
      </section>
    </div>
  );
}
