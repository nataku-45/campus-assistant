import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { GroupSelect } from "./GroupSelect";
import { LogoMark } from "./Logo";
import { DownloadIcon } from "./PlatformIcons";
import { SearchForm } from "./SearchForm";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { todayInMoscow } from "../lib/date";
import { BuildingIcon, CalendarIcon, ChevronRightIcon, HeartIcon, ListIcon, MapPinIcon, SettingsIcon, ShieldIcon } from "./icons";

const NAV_ITEMS = [
  { to: "/calendar", label: "Календарь", title: "Календарь недели", Icon: CalendarIcon },
  { to: "/catalog", label: "Афиша", title: "Афиша Москвы и Мосполитеха", Icon: ListIcon },
  { to: "/organizations", label: "Сообщество", compact: "Клубы", title: "Сообщество Мосполитеха", Icon: BuildingIcon },
  { to: "/buildings", label: "Корпусы", title: "Карта корпусов и аудиторий", Icon: MapPinIcon },
  { to: "/favorites", label: "Избранное", overflow: true, title: "Избранные мероприятия", Icon: HeartIcon },
  { to: "/settings", label: "Настройки", overflow: true, title: "Настройки", Icon: SettingsIcon },
  { to: "/admin", label: "Редактор", overflow: true, title: "Редакторская панель", Icon: ShieldIcon },
  { to: "/download", label: "Приложение", overflow: true, title: "Скачать приложение", Icon: DownloadIcon },
];
const isSection = (pathname: string, route: string) => pathname === route || pathname.startsWith(`${route}/`);

export function AppShell() {
  const { pathname } = useLocation();
  const compactLabels = useMediaQuery("(max-width: 620px)");
  const [calendarDay, setCalendarDay] = useState(todayInMoscow);
  const scrollViewport = useRef<HTMLElement>(null);
  const moreMenu = useRef<HTMLDetailsElement>(null);
  const moreTrigger = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    scrollViewport.current?.scrollTo({ top: 0, left: 0, behavior: "instant" });
    if (moreMenu.current) moreMenu.current.open = false;
  }, [pathname]);
  useEffect(() => {
    const closeOnOutside = (event: PointerEvent) => {
      const menu = moreMenu.current;
      if (menu?.open && event.target instanceof Node && !menu.contains(event.target)) menu.open = false;
    };
    document.addEventListener("pointerdown", closeOnOutside);
    return () => document.removeEventListener("pointerdown", closeOnOutside);
  }, []);
  const currentSection = NAV_ITEMS.find(({ to }) => isSection(pathname, to))?.label
    ?? (pathname.startsWith("/events/") ? "Мероприятие" : "Обзор");
  const isBuildings = isSection(pathname, "/buildings");
  return (
    <div className="app-shell">
      <span className="route-progress" key={pathname} aria-hidden="true" />
      <a className="skip-link" href="#main-content">
        Перейти к содержимому
      </a>

      <nav className="rail" aria-label="Основная навигация">
        <Link className="rail-logo" to="/calendar" aria-label="Внеучебка — на главную">
          <span className="rail-mark" aria-hidden="true"><LogoMark size={34} /></span>
          <span className="rail-wordmark" aria-hidden="true">Внеучебка<small>Московский Политех</small></span>
        </Link>
        <span className="rail-heading" aria-hidden="true">Пространство</span>
        <div className="rail-nav">
          {NAV_ITEMS.map(({ to, label, compact, overflow, title, Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) => `rail-link${isActive ? " active" : ""}${to === "/settings" ? " is-utility-start" : ""}${overflow ? " rail-link-overflow" : ""}`}
              title={title}
              aria-label={compactLabels && compact ? compact : label}
            >
              <span className="rail-icon"><Icon size={17} /></span>
              <span className="rail-label">{compact ? <><span className="rail-label-full">{label}</span><span className="rail-label-compact">{compact}</span></> : label}</span>
            </NavLink>
          ))}
          <details className="rail-more" ref={moreMenu} onKeyDown={(event) => {
            if (event.key !== "Escape" || !event.currentTarget.open) return;
            event.preventDefault();
            event.currentTarget.open = false;
            moreTrigger.current?.focus();
          }}>
            <summary className={`rail-link${NAV_ITEMS.some(({ to, overflow }) => overflow && isSection(pathname, to)) ? " active" : ""}`} ref={moreTrigger}>
              <span className="rail-icon" aria-hidden="true"><svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.7" /><circle cx="12" cy="12" r="1.7" /><circle cx="19" cy="12" r="1.7" /></svg></span>
              <span className="rail-label">Ещё</span>
            </summary>
            <div className="rail-more-menu">
              {NAV_ITEMS.filter(({ overflow }) => overflow).map(({ to, label, Icon }) => (
                <NavLink key={to} to={to} onClick={() => { if (moreMenu.current) moreMenu.current.open = false; }}><Icon size={19} /> {label}</NavLink>
              ))}
            </div>
          </details>
        </div>
        <div className="rail-footer" aria-hidden="true">
          <span className="rail-footer-spark" />
          <span>Цифровой кампус</span>
        </div>
      </nav>

      <div className="app-body">
        <header className="topbar">
          <Link to="/calendar" className="brand" aria-label="Календарь Внеучебки · Московский Политех">
            <span className="brand-mark" aria-hidden="true"><LogoMark size={29} /></span>
            <span className="brand-text">
              <span className="brand-org">Московский Политех</span>
              <span className="brand-name">Внеучебка</span>
            </span>
          </Link>

          <div className="topbar-context">
            <Link to="/calendar">Кампус</Link><ChevronRightIcon size={13} /><span>{currentSection}</span>
          </div>
          <div className="topbar-spacer" />
          <GroupSelect />
          {!isBuildings && <SearchForm />}
        </header>

        <main className="page" id="main-content" ref={scrollViewport} tabIndex={0}>
          <Outlet context={{ calendarDay, setCalendarDay }} />
        </main>
      </div>
    </div>
  );
}
