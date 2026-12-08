import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import { buildingByKey, floorsFor, planTitle, roomsForFloor, territory } from "../lib/campus-map";
import type { Plan, Room, RouteGraph, RouteStep } from "../lib/campus-map";
import { ArrowLeftIcon, ListIcon } from "./icons";

type Point = { x: number; y: number };
type Camera = Point & { zoom: number };
type Size = { w: number; h: number };
type Marker = { room: Room; point: Point; code?: string };
type Label = Point & { width: number; height: number; room: Room; text: string; selected: boolean };
const home: Camera = { x: 0, y: 0, zoom: 1 };
const clamp = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n));
const campusPins = [
  { x: 2028, y: 2380, key: "A" }, { x: 1188, y: 694, key: "B" }, { x: 5090, y: 3124, key: "N" },
  { x: 6805, y: 2540, key: "ND" }, { x: 3058, y: 3065, key: "V" },
];

function labelText(title: string) {
  return title.match(/^(?:[\p{L}]{1,3}[-‑ ]?)?\d{2,5}(?:[-‑]\d{1,4})?[\p{L}]?(?=\s|$)/u)?.[0];
}

function project(point: Point, sheet: Size, viewport: Size, camera: Camera, scale: number): Point {
  return { x: (viewport.w - sheet.w * scale) / 2 + camera.x + point.x * scale,
    y: (viewport.h - sheet.h * scale) / 2 + camera.y + point.y * scale };
}

function placeLabels(markers: Marker[], selected: Marker | null, sheet: Size, viewport: Size, camera: Camera, scale: number, font: number): Label[] {
  const labels: Label[] = [];
  const height = Math.max(44, Math.ceil(font * 1.35 + 12));
  const candidates = selected ? [selected, ...markers.filter(({ room }) => room.key !== selected.room.key)] : markers;
  for (const { room, point, code } of candidates) {
    const active = room.key === selected?.room.key;
    if (!active && camera.zoom < 1.7) continue;
    const text = code ?? (active ? room.title : undefined);
    if (!text) continue;
    const { x, y } = project(point, sheet, viewport, camera, scale);
    if (x < 0 || x > viewport.w || y < 0 || y > viewport.h) continue;
    const width = Math.min(195, viewport.w - 18, Math.max(52, Math.ceil(text.length * font * .7 + 16)));
    const center = clamp(x, width / 2 + 5, viewport.w - width / 2 - 5);
    // Do not shift a non-selected label to the other side of a neighbouring room.
    if (!active && Math.abs(center - x) > 12) continue;
    const top = y - height / 2 - 5;
    if (top - height / 2 < 4 || top + height / 2 > viewport.h - 4) continue;
    if (labels.some((other) => Math.abs(other.x - center) < (other.width + width) / 2 + 5 && Math.abs(other.y - top) < height + 5)) continue;
    labels.push({ room, text, x: center, y: top, width, height, selected: active });
    if (labels.length >= 16) break;
  }
  return labels;
}

export function CampusPlan({ plan, graph, room, steps, onPlan, onRoom, onList }: {
  plan: Plan; graph: RouteGraph | null; room: Room | null; steps: RouteStep[];
  onPlan: (plan: Plan) => void; onRoom: (room: Room) => void; onList: () => void;
}) {
  const building = buildingByKey.get(plan.building)!;
  const canvas = useRef<HTMLDivElement>(null);
  const pointers = useRef(new Map<number, Point>());
  const motion = useRef({ x: 0, y: 0, zoom: 1 });
  const frame = useRef<number | null>(null);
  const centeredRoom = useRef<string | null>(null);
  const [camera, setCamera] = useState(home);
  const [viewport, setViewport] = useState({ w: 0, h: 0, rem: 16 });
  const [image, setImage] = useState<Size | null>(null);
  const [failed, setFailed] = useState(false);
  const [panTouch, setPanTouch] = useState(false);
  const [moving, setMoving] = useState(false);

  useEffect(() => {
    const element = canvas.current!;
    function resize() {
      const w = element.clientWidth, h = element.clientHeight;
      const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
      setViewport((old) => old.w === w && old.h === h && old.rem === rem ? old : { w, h, rem });
    }
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    resize();
    return () => { observer.disconnect(); if (frame.current !== null) cancelAnimationFrame(frame.current); };
  }, []);

  function zoom(factor: number) {
    setCamera((prev) => {
      const next = clamp(prev.zoom * factor, .7, 6);
      const ratio = next / prev.zoom;
      return { x: prev.x * ratio, y: prev.y * ratio, zoom: next };
    });
  }

  function pointerDown(event: PointerEvent<HTMLDivElement>) {
    if ((event.pointerType === "touch" ? !panTouch : event.button !== 0) || (event.target as Element).closest("button")) return;
    if (pointers.current.size >= 2) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
  }
  function pointerMove(event: PointerEvent<HTMLDivElement>) {
    const last = pointers.current.get(event.pointerId);
    if (!last) return;
    const next = { x: event.clientX, y: event.clientY };
    const other = [...pointers.current].find(([id]) => id !== event.pointerId)?.[1];
    pointers.current.set(event.pointerId, next);
    const divisor = other ? 2 : 1;
    motion.current.x += (next.x - last.x) / divisor;
    motion.current.y += (next.y - last.y) / divisor;
    if (other) motion.current.zoom *= Math.hypot(next.x - other.x, next.y - other.y) / Math.max(1, Math.hypot(last.x - other.x, last.y - other.y));
    if (frame.current !== null) return;
    frame.current = requestAnimationFrame(() => {
      frame.current = null;
      const delta = motion.current;
      motion.current = { x: 0, y: 0, zoom: 1 };
      if (!delta.x && !delta.y && delta.zoom === 1) return;
      setMoving(pointers.current.size > 0);
      setCamera((prev) => {
        const nextZoom = clamp(prev.zoom * delta.zoom, .7, 6);
        const ratio = nextZoom / prev.zoom;
        return { x: clamp(prev.x * ratio + delta.x, -viewport.w * 3, viewport.w * 3),
          y: clamp(prev.y * ratio + delta.y, -viewport.h * 3, viewport.h * 3), zoom: nextZoom };
      });
    });
  }
  function stopPointer(event: PointerEvent<HTMLDivElement>) {
    pointers.current.delete(event.pointerId);
    if (!pointers.current.size) setMoving(false);
  }
  function keyboard(event: KeyboardEvent<HTMLDivElement>) {
    if (event.target !== event.currentTarget) return;
    const directions: Record<string, Point> = { ArrowLeft: { x: 55, y: 0 }, ArrowRight: { x: -55, y: 0 }, ArrowUp: { x: 0, y: 55 }, ArrowDown: { x: 0, y: -55 } };
    const delta = directions[event.key];
    if (delta) setCamera((prev) => ({ ...prev, x: clamp(prev.x + delta.x, -viewport.w * 3, viewport.w * 3), y: clamp(prev.y + delta.y, -viewport.h * 3, viewport.h * 3) }));
    else if (event.key === "+" || event.key === "=") zoom(1.35);
    else if (event.key === "-") zoom(1 / 1.35);
    else if (event.key === "0" || event.key === "Home") setCamera(home);
    else if (event.key === "Escape" && panTouch) setPanTouch(false);
    else return;
    event.preventDefault();
  }

  const fitted = image && viewport.w && viewport.h ? Math.max(0, Math.min((viewport.w - 30) / image.w, (viewport.h - 27) / image.h)) : 0;
  const scale = fitted * camera.zoom;
  const selectedPoint = room && graph?.roomPoint(room);
  const focused = selectedPoint?.plan === plan.key ? selectedPoint : null;
  const markers: Marker[] = useMemo(() => graph && !building.territory ? roomsForFloor(plan.key).flatMap((entry) => {
    const point = graph.roomPoint(entry);
    return point ? [{ room: entry, point, code: labelText(entry.title) }] : [];
  }) : [], [graph, building.territory, plan.key]);
  useEffect(() => {
    if (!room || !focused) { centeredRoom.current = null; return; }
    if (!image || fitted <= 0 || centeredRoom.current === room.key) return;
    centeredRoom.current = room.key;
    const zoom = viewport.w < 480 ? 2.1 : 1.45;
    const scaled = fitted * zoom;
    const maxX = Math.max(0, (image.w * scaled - viewport.w) / 2 + 15);
    const maxY = Math.max(0, (image.h * scaled - viewport.h) / 2 + 15);
    setCamera({ x: clamp((image.w / 2 - focused.x) * scaled, -maxX, maxX),
      y: clamp((image.h / 2 - focused.y) * scaled, -maxY, maxY), zoom });
  }, [room, focused, image, fitted, viewport.w, viewport.h]);

  const font = viewport.rem * .9375;
  const labels = !moving && !building.territory && image && scale > 0 && viewport.w > 48
    ? placeLabels(markers, room && focused ? { room, point: focused, code: labelText(room.title) } : null, image, viewport, camera, scale, font) : [];
  const plansOnRoute = steps.filter((step) => step.plan === plan.key);
  const source = `/campus-plans/${encodeURIComponent(plan.key)}.svg`;
  const changed = camera.x !== 0 || camera.y !== 0 || camera.zoom !== 1;

  return <section className="cn-map" data-overview={building.territory || undefined} aria-label="Карта корпуса">
    <header className="cn-map-header">
      <div className="cn-map-heading"><h2>{building.territory ? "Большая Семёновская" : planTitle(plan)}</h2>{building.territory && <p>Нажмите на букву нужного корпуса.</p>}</div>
      {building.territory ? <button className="btn btn-ghost cn-back-list" onClick={onList}><ListIcon size={17} /> Список корпусов</button>
        : <button className="btn cn-floor-list" onClick={onList}><ListIcon size={17} /> Аудитории</button>}
    </header>
    {!building.territory && <div className="cn-floors" role="group" aria-label="Этажи">
      <span>Этаж</span>{floorsFor(building).map((level) => <button className="chip" key={level.key} aria-label={`${level.floor}-й этаж`} aria-pressed={level.key === plan.key} onClick={() => onPlan(level)}>{level.floor}</button>)}
    </div>}
    <div className="cn-map-controls">
      {!building.territory && building.location === "BS" && <button className="btn btn-ghost cn-back-campus" onClick={() => onPlan(territory)}><ArrowLeftIcon size={16} /> Территория</button>}
      <button className="btn btn-ghost cn-pan-toggle" aria-pressed={panTouch} onClick={() => setPanTouch((prev) => !prev)}>{panTouch ? "Готово" : "Двигать карту"}</button>
      <div className="cn-zoom" role="group" aria-label="Масштаб">
        {changed && <button className="btn btn-ghost cn-reset" aria-label="Вернуть исходный масштаб" onClick={() => setCamera(home)}>↺</button>}
        <button className="btn" aria-label="Отдалить" disabled={camera.zoom <= .7} onClick={() => zoom(1 / 1.35)}>−</button>
        <button className="btn" aria-label="Приблизить" disabled={camera.zoom >= 6} onClick={() => zoom(1.35)}>+</button>
      </div>
    </div>
    <div className="cn-canvas" data-pan={panTouch || undefined} data-moving={moving || undefined} ref={canvas} tabIndex={0}
      aria-label="План: стрелки перемещают карту, плюс и минус меняют масштаб, Home сбрасывает вид"
      onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={stopPointer} onPointerCancel={stopPointer} onLostPointerCapture={stopPointer} onKeyDown={keyboard}>
      <div className="cn-sheet" style={image ? { width: image.w * scale, height: image.h * scale, transform: `translate(calc(-50% + ${camera.x}px), calc(-50% + ${camera.y}px))` } : { visibility: "hidden" }}>
        <img src={source} alt="" draggable={false} decoding="async" onLoad={(event) => setImage({ w: event.currentTarget.naturalWidth, h: event.currentTarget.naturalHeight })} onError={() => setFailed(true)} />
        {image && scale > 0 && (plansOnRoute.length > 0 || focused) && <svg className="cn-overlay" viewBox={`0 0 ${image.w} ${image.h}`} aria-hidden="true">
          {plansOnRoute.map((step, index) => <polyline key={index} className="cn-route-line" points={step.points.map(({ x, y }) => `${x},${y}`).join(" ")} />)}
          {room && focused && <><use className="cn-pin-active" href={`${source}#${encodeURIComponent(room.key)}`} /><circle className="cn-selected-pin" cx={focused.x} cy={focused.y} r={9 / scale} /></>}
        </svg>}
      </div>
      {building.territory && image && scale > 0 && campusPins.map((pin) => {
        const entry = buildingByKey.get(pin.key)!;
        const { x, y } = project(pin, image, viewport, camera, scale);
        if (x < 18 || x > viewport.w - 18 || y < 18 || y > viewport.h - 18) return null;
        return <button key={pin.key} className="cn-building-pin" type="button" aria-label={`Открыть корпус ${entry.title}`} style={{ left: x, top: y }} onClick={() => onPlan(floorsFor(entry)[0])}>{entry.title}</button>;
      })}
      {labels.map((label) => <button key={label.room.key} type="button" className="cn-room-label" data-selected={label.selected || undefined}
        aria-label={`Открыть ${label.room.title}`} onClick={() => onRoom(label.room)} style={{ left: label.x, top: label.y, width: label.width, height: label.height, fontSize: font }}>{label.text}</button>)}
      {!image && <p className="cn-canvas-message" role="status">{failed ? "План не загрузился. Можно выбрать помещение из списка." : "Загружаем план…"}</p>}
    </div>
    {(panTouch || (!building.territory && !room)) && <p className="cn-map-footer">{panTouch ? "Переместите карту пальцем и нажмите «Готово»." : camera.zoom < 1.7 ? "Выберите аудиторию в списке или приблизьте карту." : "Нажмите на номер в рамке, чтобы открыть аудиторию."}</p>}
  </section>;
}
