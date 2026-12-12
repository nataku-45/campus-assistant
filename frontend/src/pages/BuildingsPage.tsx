import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { CampusPlan } from "../components/CampusPlan";
import { SelectMenu } from "../components/SelectMenu";
import { ArrowLeftIcon, ChevronDownIcon, ChevronRightIcon, CloseIcon, ListIcon, MapPinIcon, SearchIcon } from "../components/icons";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { buildingByKey, buildings, findRooms, floorsFor, loadGraph, locations, planByKey, planTitle, roomByKey, roomLocation, roomsForFloor, territory } from "../lib/campus-map";
import type { Campus, Plan, Room, RouteGraph, RouteStep } from "../lib/campus-map";
import "../styles/campus-map.css";

const suggestionKeys = ["a-0-enter", "n-4-coffee", "bs-territory-street-kpp", "a-100"];
const suggested = suggestionKeys.flatMap((key) => roomByKey.get(key) ?? []);
const storageKey = "campus-map-favorites";
type View = "buildings" | "map" | "floor" | "search" | "route" | "favorites";

function dismissDetails(event: KeyboardEvent<HTMLDetailsElement>) {
  if (event.key !== "Escape" || !event.currentTarget.open) return;
  event.preventDefault();
  event.currentTarget.open = false;
  event.currentTarget.querySelector("summary")?.focus();
}

function MapIcon({ size = 23 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15M15 6v15" /></svg>;
}

function RouteIcon({ size = 23 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true"><circle cx="18" cy="5" r="2" /><circle cx="6" cy="19" r="2" /><path d="M13 5H8a3 3 0 0 0 0 6h7a4 4 0 0 1 0 8h-4" /></svg>;
}

function StarIcon({ size = 22, filled = false }: { size?: number; filled?: boolean }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden="true"><path d="m12 2 3 6 6.6 1-4.8 4.7 1.2 6.6L12 17.2l-6 3.1 1.2-6.6L2.4 9 9 8z" /></svg>;
}

function CampusCard({ location, current, expanded, onToggle, onPlan }: { location: Campus; current: Plan; expanded: boolean; onToggle: () => void; onPlan: (plan: Plan) => void }) {
  const menuId = `campus-location-${location.key}`;
  const title = location.title[0].toUpperCase() + location.title.slice(1);
  const entries = buildings.filter((building) => building.location === location.key);
  return <article className="cn-campus-card" data-active={entries.some((building) => building.key === current.building)}>
    <h3><button className="cn-campus-toggle" type="button" aria-expanded={expanded} aria-controls={menuId} onClick={onToggle}>
      <span className="cn-campus-code">{location.short}</span>
      <span className="cn-campus-name"><strong>{title}</strong><small>{location.address}</small></span>
      <ChevronDownIcon className="cn-chevron" size={17} />
    </button></h3>
    <div className="cn-campus-buttons" id={menuId} hidden={!expanded}>{entries.map((building) =>
      <button key={building.key} className="chip" type="button" aria-pressed={current.building === building.key}
        aria-label={building.territory ? "Территория" : `Корпус ${building.title}`} onClick={() => onPlan(floorsFor(building)[0])}>
        {building.territory && <MapIcon size={15} />}{building.title}
      </button>,
    )}</div>
  </article>;
}

function RoomList({ values, onSelect, selected }: { values: Room[]; onSelect: (room: Room) => void; selected?: string }) {
  return <ul className="cn-room-results">{values.map((room) => <li key={room.key}>
    <button type="button" aria-current={room.key === selected ? "true" : undefined} onClick={() => onSelect(room)}><MapPinIcon size={18} /><span><b>{room.title}</b><small>{roomLocation(room)}</small></span><ChevronRightIcon className="cn-result-arrow" size={17} /></button>
  </li>)}</ul>;
}

function RoomPicker({ label, value, graph, onChange }: { label: string; value: Room | null; graph: RouteGraph | null; onChange: (room: Room | null) => void }) {
  const [input, setInput] = useState("");
  const results = useMemo(() => graph && input.trim() ? findRooms(input, (room) => Boolean(graph.roomPoint(room))).slice(0, 6) : [], [graph, input]);
  return <div className="cn-room-picker">
    <label>{label}<input className="input" aria-label={label} value={value?.title ?? input} placeholder="Аудитория или помещение" autoComplete="off"
      onChange={(event) => { if (value) onChange(null); setInput(event.target.value); }} /></label>
    {value && <button className="btn btn-ghost cn-clear-room" type="button" aria-label={`Очистить поле «${label}»`} onClick={() => { onChange(null); setInput(""); }}><CloseIcon size={16} /></button>}
    {!value && input.trim() && (results.length ? <RoomList values={results} onSelect={(room) => { setInput(""); onChange(room); }} /> : <p className="cn-muted">{graph ? "Помещение с точкой на маршруте не найдено." : "Загружаем данные для маршрутов…"}</p>)}
  </div>;
}

function initialFavorites(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
    return Array.isArray(saved) ? saved.filter((key) => typeof key === "string" && roomByKey.has(key)) : [];
  } catch { return []; }
}

export default function BuildingsPage() {
  useDocumentTitle("Корпусы");
  const [params, setParams] = useSearchParams();
  const activeRoom = roomByKey.get(params.get("room") ?? "") ?? null;
  const current = (activeRoom && planByKey.get(activeRoom.plan)) ?? planByKey.get(params.get("plan") ?? "") ?? territory;
  const requested = params.get("view");
  const view: View = requested === "favorites" || requested === "more" ? "favorites"
    : requested === "buildings" || requested === "map" || requested === "floor" || requested === "search" || requested === "route" ? requested
    : activeRoom || params.has("plan") ? "map" : "buildings";
  const building = buildingByKey.get(current.building)!;
  const currentLocation = building.location;
  const [expanded, setExpanded] = useState<string | null>(currentLocation);
  const linkedQuery = params.get("q") ?? "";
  const [input, setInput] = useState(linkedQuery);
  const query = useDeferredValue(input);
  const [limit, setLimit] = useState(12);
  const [from, setFrom] = useState<Room | null>(null);
  const [to, setTo] = useState<Room | null>(null);
  const [steps, setSteps] = useState<RouteStep[]>([]);
  const [routeError, setRouteError] = useState("");
  const [graph, setGraph] = useState<RouteGraph | null>(null);
  const [graphFailed, setGraphFailed] = useState(false);
  const [favorites, setFavorites] = useState(initialFavorites);
  const [copyStatus, setCopyStatus] = useState("");
  const [compact, setCompact] = useState<boolean | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const tools = useRef<HTMLDivElement>(null);
  const panelScroll = useRef<HTMLDivElement>(null);
  const panelHeading = useRef<HTMLHeadingElement>(null);
  const extras = useRef<HTMLDetailsElement>(null);
  const showSearch = view === "search";
  const showRoute = view === "route";
  const showFavorites = view === "favorites";
  const showFloor = !building.territory && (view === "floor" || view === "map");
  const showLocations = !showSearch && !showRoute && !showFavorites && !showFloor;
  const showMap = view === "map" || compact === false;
  const needGraph = showRoute || Boolean(activeRoom) || (showMap && !building.territory);

  useEffect(() => {
    const element = root.current!;
    const update = () => setCompact(element.clientWidth <= 800);
    const closeMenus = (event: PointerEvent) => {
      if (!(event.target instanceof Node)) return;
      for (const menu of element.querySelectorAll<HTMLDetailsElement>("details[open]")) {
        if (!menu.contains(event.target)) menu.open = false;
      }
    };
    const observer = new ResizeObserver(update);
    observer.observe(element);
    document.addEventListener("pointerdown", closeMenus);
    update();
    return () => { observer.disconnect(); document.removeEventListener("pointerdown", closeMenus); };
  }, []);
  useEffect(() => {
    if (!needGraph) return;
    let active = true;
    loadGraph().then((data) => { if (active) setGraph(data); }, () => { if (active) setGraphFailed(true); });
    return () => { active = false; };
  }, [needGraph]);
  useEffect(() => setExpanded(currentLocation), [currentLocation]);
  useEffect(() => { if (linkedQuery) setInput(linkedQuery); }, [linkedQuery]);
  useEffect(() => setLimit(12), [current.key]);
  useEffect(() => {
    if (compact === false && view === "map" && (activeRoom || steps.length)) {
      panelScroll.current?.scrollTo({ top: 0, behavior: "instant" });
    }
  }, [compact, view, activeRoom, steps.length]);
  useEffect(() => {
    const toolbar = tools.current;
    const page = toolbar?.closest(".page");
    if (toolbar && page && compact && (view === "map" || toolbar.getBoundingClientRect().top < page.getBoundingClientRect().top)) {
      toolbar.scrollIntoView({ block: "start", behavior: "instant" });
    }
  }, [view, compact]);

  function open(next: View, plan = current, room: Room | null = null, replace = false) {
    setCopyStatus("");
    if (extras.current) extras.current.open = false;
    const values = new URLSearchParams();
    if (next !== "buildings" || plan.key !== territory.key) values.set("view", next);
    if (plan.key !== territory.key) values.set("plan", plan.key);
    if (room) values.set("room", room.key);
    if (values.toString() !== params.toString()) setParams(values, { replace });
  }

  function selectRoom(room: Room) {
    if (view === "map" && room.key === activeRoom?.key && !steps.length) return;
    setSteps([]);
    setInput("");
    search.current?.blur();
    open("map", planByKey.get(room.plan)!, room);
  }

  function toggleFavorite(room: Room) {
    const next = favorites.includes(room.key) ? favorites.filter((key) => key !== room.key) : [...favorites, room.key];
    setFavorites(next);
    try { localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* storage may be disabled */ }
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopyStatus("Ссылка скопирована");
    } catch { setCopyStatus("Скопируйте адрес из строки браузера"); }
  }

  function routeTo(room: Room, end: "from" | "to") {
    if (end === "from") setFrom(room);
    else setTo(room);
    setRouteError("");
    open("route");
  }

  function routeFromPoint(room: Room) {
    setTo(room);
    setRouteError("");
    if (!graph) {
      open("route");
      return;
    }
    const plan = planByKey.get(room.plan);
    const entrance = plan
      ? floorsFor(buildingByKey.get(plan.building)!).flatMap((level) => roomsForFloor(level.key))
        .find((candidate) => candidate.type === "buildingEntrance" && graph.roomPoint(candidate))
      : undefined;
    // Only an explicit start should persist when the next destination is in another building.
    const start = from ?? entrance;
    if (!start) {
      open("route");
      return;
    }
    const result = graph.route(start, room);
    if (!result.length) {
      setSteps([]);
      setRouteError("Не удалось найти проход. Выберите другой вход или аудиторию.");
      open("route");
      return;
    }
    setSteps(result);
    setRouteError("");
    open("map", planByKey.get(result[0].plan)!, null);
  }

  function buildRoute(event: FormEvent) {
    event.preventDefault();
    if (!graph || !from || !to) return;
    const result = graph.route(from, to);
    setSteps(result);
    if (!result.length) {
      setRouteError("Не удалось найти проход между этими точками. Попробуйте выбрать вход в нужный корпус.");
      return;
    }
    setRouteError("");
    open("map", planByKey.get(result[0].plan)!);
  }

  const roomResults = useMemo(() => query.trim() ? findRooms(query) : suggested, [query]);
  const favoriteRooms = favorites.flatMap((key) => roomByKey.get(key) ?? []);
  const floorRooms = showFloor ? roomsForFloor(current.key) : [];
  const destinationPlan = to && planByKey.get(to.plan);
  const entryOption = showRoute && !from && destinationPlan && graph
    ? floorsFor(buildingByKey.get(destinationPlan.building)!).flatMap((level) => roomsForFloor(level.key)).find((room) => room.type === "buildingEntrance" && graph.roomPoint(room)) : null;
  const routeSelect = (level: Plan) => { setInput(""); open("map", level); };
  const openList = () => {
    setInput("");
    open(building.territory ? "buildings" : "floor", current, activeRoom);
    requestAnimationFrame(() => panelHeading.current?.focus({ preventScroll: true }));
  };
  const panelTitle = showSearch ? (query.trim() ? "Результаты поиска" : "Часто ищут") : showRoute ? "Как пройти?"
    : showFavorites ? "Сохранённые места" : showFloor ? "Аудитории на этаже" : "Выберите корпус";
  const roomCard = view === "map" && activeRoom && <section key={activeRoom.key} className="cn-room-sheet" aria-label="Выбранное помещение">
    <header><div><h2>{activeRoom.title}</h2><p>{roomLocation(activeRoom)}{activeRoom.subtitle && ` · ${activeRoom.subtitle}`}</p></div><button className="btn btn-ghost cn-icon-button" aria-label="Закрыть помещение" onClick={() => open("map", current, null, true)}><CloseIcon size={20} /></button></header>
    <div className="cn-room-actions">{graph?.roomPoint(activeRoom) && <button className="btn btn-primary" onClick={() => routeTo(activeRoom, "to")}><RouteIcon size={18} /> Как пройти</button>}
      <button className="chip" aria-label="Сохранить аудиторию" aria-pressed={favorites.includes(activeRoom.key)} onClick={() => toggleFavorite(activeRoom)}><StarIcon size={17} filled={favorites.includes(activeRoom.key)} /> {favorites.includes(activeRoom.key) ? "Сохранено" : "Сохранить"}</button>
      <details className="cn-extra cn-room-more" onKeyDown={dismissDetails}><summary className="btn btn-ghost" aria-label="Другие действия с аудиторией"><span aria-hidden="true">⋯</span></summary><div>
        <button className="btn" onClick={(event) => { event.currentTarget.closest("details")?.removeAttribute("open"); void copyLink(); }}>Скопировать ссылку</button>
        {graph?.roomPoint(activeRoom) && <button className="btn" onClick={() => routeTo(activeRoom, "from")}>Начать маршрут здесь</button>}
      </div></details>
    </div>
    {copyStatus && <p role="status">{copyStatus}</p>}
  </section>;
  const routeCard = view === "map" && steps.length > 0 && !activeRoom && <section className="cn-route-steps" aria-label="Шаги маршрута">
    <header><h2>Шаги маршрута</h2><button className="btn btn-ghost cn-icon-button" aria-label="Убрать маршрут" onClick={() => setSteps([])}><CloseIcon size={18} /></button></header>
    <ol>{steps.map((step, index) => {
      const level = planByKey.get(step.plan)!;
      return <li key={index}>
        <button type="button" aria-pressed={current.key === step.plan} onClick={() => {
          routeSelect(level);
          if (compact) root.current?.querySelector(".cn-map")?.scrollIntoView({ block: "start" });
        }}>
          <strong>{index + 1}. {planTitle(level)}</strong>
          {step.instructions.map((text) => <span key={text}>{text}</span>)}
        </button>
      </li>;
    })}</ol>
  </section>;

  return <div className="cn" ref={root} data-view={view}>
    <header className="page-header cn-hero">
      <div className="page-title-block"><h1>Корпусы</h1><p className="page-subtitle">Найдите аудиторию по номеру или выберите корпус.</p></div>
    </header>
    <div className="cn-toolbar" ref={tools}>
      <div className="cn-search-input" role="search"><SearchIcon size={20} /><input className="input" ref={search} type="search" aria-label="Поиск аудиторий" placeholder="Аудитория: А-200" value={input} autoComplete="off"
        onFocus={() => { if (!showSearch) open("search"); }}
        onChange={(event) => { setInput(event.target.value); if (!showSearch) open("search"); }}
        onKeyDown={(event) => {
          if (event.key === "Escape" && showSearch) { event.preventDefault(); openList(); }
          if (event.key !== "Enter") return;
          event.preventDefault();
          const matches = input.trim() ? findRooms(input) : suggested;
          if (matches.length === 1) selectRoom(matches[0]);
          else panelHeading.current?.focus();
        }} /></div>
      <details className="cn-extra" ref={extras} onKeyDown={dismissDetails}>
        <summary className="btn">Действия <ChevronDownIcon size={16} /></summary>
        <div><button className="btn" onClick={() => open("route")}><RouteIcon size={18} /> Как пройти</button><button className="btn" onClick={() => open("favorites")}><StarIcon size={18} /> Сохранённые</button></div>
      </details>
      <div className="cn-switch" role="group" aria-label="Вид навигации">
        <button className="chip cn-location-tool" aria-pressed={view !== "map"} onClick={openList}><ListIcon size={18} /> Список</button>
        <button className="chip cn-map-switch" aria-pressed={view === "map"} onClick={() => { setInput(""); open("map", current, activeRoom); }}><MapIcon size={18} /> Карта</button>
      </div>
    </div>

    <div className="cn-workspace">
      {!(compact && view === "map") && <section className="cn-panel" aria-labelledby="cn-panel-title">
        <div className="cn-panel-scroll" ref={panelScroll}>
        {!showLocations && !showFloor && <button className="btn btn-ghost cn-panel-back" onClick={openList}><ArrowLeftIcon size={16} /> Назад к списку</button>}
        {showFloor && <button className="btn btn-ghost cn-panel-back" onClick={() => { setExpanded(currentLocation); open("buildings"); }}><ArrowLeftIcon size={16} /> Все корпуса</button>}
        {compact === false && (roomCard || routeCard)}
        <header className="cn-panel-head"><h2 id="cn-panel-title" ref={panelHeading} tabIndex={-1}>{panelTitle}</h2>
          <p>{showSearch ? (query.trim() ? "Проверьте корпус и этаж в строке результата." : "Можно ввести номер или название.") : showRoute ? "Выберите, откуда и куда хотите пройти." : showFavorites ? "Места, сохранённые на этом устройстве." : showFloor ? planTitle(current) : "Раскройте нужный адрес."}</p>
        </header>
        {showFloor && <label className="cn-list-floor">Этаж <SelectMenu ariaLabel="Этаж в списке" value={current.key} onChange={(value) => {
          const level = planByKey.get(value);
          if (level) open("floor", level);
        }} options={floorsFor(building).map((level) => ({ value: level.key, label: `${level.floor}-й этаж` }))} /></label>}
        {showLocations && <div className="cn-locations">{locations.map((location) => <CampusCard key={location.key} location={location} current={current} expanded={expanded === location.key} onToggle={() => setExpanded((prev) => prev === location.key ? null : location.key)} onPlan={routeSelect} />)}</div>}
        {showFloor && (floorRooms.length ? <><RoomList values={floorRooms.slice(0, limit)} onSelect={selectRoom} selected={activeRoom?.key} />
          {floorRooms.length > limit && <button className="btn cn-more-rooms" onClick={() => setLimit(limit + 16)}>Показать ещё</button>}</> : <p className="cn-muted">Для этого этажа нет списка помещений.</p>)}
        {showSearch && (roomResults.length ? <RoomList values={roomResults} onSelect={selectRoom} /> : <p className="cn-muted" role="status">Ничего не найдено. Проверьте номер или название.</p>)}
        {showRoute && <form className="cn-route-form" onSubmit={buildRoute}>
          <RoomPicker label="Откуда" value={from} graph={graph} onChange={(room) => { setFrom(room); setRouteError(""); }} />
          {entryOption && <button className="btn cn-use-entrance" type="button" onClick={() => { setFrom(entryOption); setRouteError(""); }}>{entryOption.title} — начать отсюда</button>}
          <RoomPicker label="Куда" value={to} graph={graph} onChange={(room) => { setTo(room); setRouteError(""); }} />
          <button type="submit" className="btn btn-primary" disabled={!graph || !from || !to || from.key === to.key}>Построить маршрут</button>
          {routeError && <p role="status">{routeError}</p>}{graphFailed && <p role="status">Данные маршрутов не загрузились. Обновите страницу.</p>}
          <p className="cn-muted">Маршруты только по доступным схемам; они могут включать лестницы.</p>
        </form>}
        {showFavorites && (favoriteRooms.length ? <RoomList values={favoriteRooms} onSelect={selectRoom} /> : <div className="cn-favorites-empty"><StarIcon size={25} /><p>Пока ничего нет. Откройте аудиторию и нажмите «Сохранить».</p><button className="btn" onClick={() => search.current?.focus()}><SearchIcon size={16} /> Найти аудиторию</button></div>)}
        </div>
      </section>}

      {showMap && <div className="cn-map-region">
        {compact !== false && roomCard}
        <CampusPlan key={current.key} plan={current} room={activeRoom} graph={graph} steps={steps} onPlan={routeSelect} onRoom={selectRoom} onRoute={routeFromPoint} onList={openList} />
        {compact !== false && routeCard}
      </div>}
    </div>
  </div>;
}
