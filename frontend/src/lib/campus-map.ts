import catalog from "./campus-map-catalog.json" with { type: "json" };

export type Campus = (typeof catalog.locations)[number];
export type Building = (typeof catalog.buildings)[number];
export type Plan = (typeof catalog.plans)[number];
export type Room = { key: string; plan: string; title: string; subtitle: string; type: string };
export type Waypoint = { id: string; plan: string; x: number; y: number };
type Edge = [string, number];
type GraphRows = [string, [string, number, number, Edge[]][]][];
type Bridge = [string, string, number, number, string];
export type RouteStep = { plan: string; points: Waypoint[]; instructions: string[] };

export const { locations, buildings, plans } = catalog;
export const rooms: Room[] = catalog.rooms.map(([key, plan, title, subtitle, type]) => ({ key, plan, title, subtitle, type }));
export const planByKey = new Map(plans.map((plan) => [plan.key, plan]));
export const buildingByKey = new Map(buildings.map((building) => [building.key, building]));
export const locationByKey = new Map(locations.map((location) => [location.key, location]));
export const roomByKey = new Map(rooms.map((room) => [room.key, room]));
export const territory = planByKey.get("BS-TERRITORY-STREET")!;
const nameOrder = new Intl.Collator("ru", { numeric: true });
const roomsByPlan = new Map<string, Room[]>();
const floorsByBuilding = new Map<string, Plan[]>();
const omitFromFloorList = new Set(["stair", "lift", "utilityRoom", "interbuildingCrossing"]);

for (const room of [...rooms].sort((a, b) => nameOrder.compare(a.title, b.title))) {
  if (omitFromFloorList.has(room.type)) continue;
  const onFloor = roomsByPlan.get(room.plan) ?? [];
  onFloor.push(room);
  roomsByPlan.set(room.plan, onFloor);
}
for (const plan of plans) {
  const inBuilding = floorsByBuilding.get(plan.building) ?? [];
  inBuilding.push(plan);
  floorsByBuilding.set(plan.building, inBuilding);
}
for (const levels of floorsByBuilding.values()) levels.sort((a, b) => Number(a.floor) - Number(b.floor));

export function floorsFor(building: Building) {
  return floorsByBuilding.get(building.key) ?? [];
}

export function roomsForFloor(plan: string) { return roomsByPlan.get(plan) ?? []; }

export function planTitle(plan: Plan) {
  const building = buildingByKey.get(plan.building)!;
  return building.territory ? `${locationByKey.get(building.location)!.short}, Территория` : `Корпус ${building.title}, ${plan.floor}-й этаж`;
}

const latinLookalikes: Record<string, string> = { a: "а", b: "в", c: "с", e: "е", h: "н", k: "к", m: "м", o: "о", p: "р", t: "т", x: "х", y: "у" };
function normalize(value: string) {
  return value.toLowerCase().replace(/[abcehkmoptxy]/g, (letter) => latinLookalikes[letter]).replace(/ё/g, "е").replace(/[^\p{L}\d]/gu, "");
}

const roomSearch = [...rooms].sort((a, b) => nameOrder.compare(a.title, b.title)).map((room) => {
  const plan = planByKey.get(room.plan)!;
  const building = buildingByKey.get(plan.building)!;
  const location = locationByKey.get(building.location)!;
  return { room, title: normalize(room.title), key: normalize(room.key), context: normalize(`${room.subtitle} ${building.title} ${location.short} ${location.title}`) };
});

export function findRooms(input: string, onlyRouteable?: (room: Room) => boolean) {
  const query = normalize(input);
  const parts = input.split(/\s+/).map(normalize).filter(Boolean);
  if (!query) return [];
  const buckets: Room[][] = [[], [], [], [], []];
  for (const { room, title, key, context } of roomSearch) {
    const score = title === query ? 0 : key === query ? 1 : title.startsWith(query) ? 2 : title.includes(query) ? 3
      : parts.every((part) => title.includes(part) || context.includes(part) || key.includes(part)) ? 4 : -1;
    if (score < 0 || buckets[score].length === 24 || (onlyRouteable && !onlyRouteable(room))) continue;
    buckets[score].push(room);
  }
  return buckets.flat().slice(0, 24);
}

export function roomLocation(room: Room) {
  const plan = planByKey.get(room.plan)!;
  const building = buildingByKey.get(plan.building)!;
  return building.territory ? planTitle(plan) : `${locationByKey.get(building.location)!.short}, ${planTitle(plan)}`;
}

const nodeId = (plan: string, id: string) => `${plan}/${id}`;
const territoryNodes: Record<string, string> = {
  "bs-territory-street-a": "bs-territory-street_12", "bs-territory-street-b": "bs-territory-street_10",
  "bs-territory-street-n": "bs-territory-street_1", "bs-territory-street-v": "bs-territory-street_11",
  "bs-territory-street-kpp": "bs-territory-street_3",
};

function createGraph(rows: GraphRows, bridges: Bridge[]) {
  const points = new Map<string, Waypoint>();
  const transitions = new Map<string, string>();
  const aliases = new Map<string, string[]>();
  const edges = new Map<string, Edge[]>();
  const addEdge = (from: string, to: string, weight: number) => {
    if (!points.has(to) || !Number.isFinite(weight) || weight < 0) return;
    const connections = edges.get(from) ?? [];
    connections.push([to, weight]);
    edges.set(from, connections);
  };
  for (const [plan, nodes] of rows) {
    for (const [id, x, y] of nodes) {
      const key = nodeId(plan, id);
      points.set(key, { id, plan, x, y });
      const keys = aliases.get(id) ?? [];
      if (!keys.includes(key)) keys.push(key);
      aliases.set(id, keys);
    }
  }
  for (const [plan, nodes] of rows) {
    for (const [id, , , neighbors] of nodes) {
      for (const [neighbor, distance] of neighbors) addEdge(nodeId(plan, id), nodeId(plan, neighbor), distance);
    }
  }
  for (const [a, b, ab, ba, kind] of bridges) {
    const first = aliases.get(territoryNodes[a] ?? a);
    const second = aliases.get(territoryNodes[b] ?? b);
    if (first?.length !== 1 || second?.length !== 1) continue;
    addEdge(first[0], second[0], ab);
    addEdge(second[0], first[0], ba);
    transitions.set(`${first[0]}>${second[0]}`, kind);
    transitions.set(`${second[0]}>${first[0]}`, kind);
  }
  const roomPoint = (room: Room) => points.get(nodeId(room.plan, territoryNodes[room.key] ?? room.key));

  function transitionText(step: RouteStep, entry: Waypoint) {
    const exit = step.points.at(-1)!;
    const kind = transitions.get(`${nodeId(exit.plan, exit.id)}>${nodeId(entry.plan, entry.id)}`);
    const source = planByKey.get(exit.plan)!;
    const target = planByKey.get(entry.plan)!;
    const destination = planTitle(target);
    if (kind === "enter-to-building") {
      return buildingByKey.get(target.building)?.territory
        ? "Выйдите из корпуса на территорию кампуса."
        : `Войдите в здание. Следующий план — ${destination}.`;
    }
    if (kind === "crossing") return `Пройдите по переходу. Следующий план — ${destination}.`;
    const delta = Number(target.floor) - Number(source.floor);
    if ((kind === "stairs" || kind === "lifts") && source.building === target.building && delta) {
      const landmark = roomByKey.get(exit.id);
      const expected = kind === "stairs" ? "stair" : "lift";
      const name = landmark?.type === expected && landmark.plan === source.key ? landmark.title
        : kind === "stairs" ? "Лестница" : "Лифт";
      const approach = step.points.length > 1 ? `Идите по линии до отметки «${name}».` : `${name}.`;
      return `${approach} ${delta > 0 ? "Поднимитесь" : "Спуститесь"} на ${target.floor}-й этаж.`;
    }
    return `Следующий план — ${destination}.`;
  }

  function route(from: Room, to: Room): RouteStep[] {
    const start = roomPoint(from);
    const finish = roomPoint(to);
    if (!start || !finish) return [];
    const startId = nodeId(start.plan, start.id);
    const finishId = nodeId(finish.plan, finish.id);
    const pending = new Set([startId]);
    const distances = new Map([[startId, 0]]);
    const previous = new Map<string, string>();
    while (pending.size) {
      let next = "";
      let best = Infinity;
      for (const id of pending) {
        const distance = distances.get(id)!;
        if (distance < best) { best = distance; next = id; }
      }
      if (next === finishId) {
        const path: Waypoint[] = [];
        for (let id: string | undefined = finishId; id; id = previous.get(id)) path.push(points.get(id)!);
        const steps: RouteStep[] = [];
        for (const point of path.reverse()) {
          const tail = steps.at(-1);
          if (tail?.plan === point.plan) tail.points.push(point);
          else {
            if (tail) tail.instructions.push(transitionText(tail, point));
            steps.push({ plan: point.plan, points: [point], instructions: [] });
          }
        }
        if (startId === finishId) {
          steps[0].instructions.push(`Начало и конец пути совпадают — ${from.title}.`);
        } else {
          steps[0].instructions.unshift(`Начните от точки «${from.title}».`);
          const last = steps.at(-1)!;
          last.instructions.push(last.points.length > 1
            ? `Пройдите по линии до «${to.title}».`
            : `Конечная точка — ${to.title}.`);
        }
        return steps;
      }
      pending.delete(next);
      for (const [id, weight] of edges.get(next) ?? []) {
        if (best + weight < (distances.get(id) ?? Infinity)) {
          distances.set(id, best + weight);
          previous.set(id, next);
          pending.add(id);
        }
      }
    }
    return [];
  }
  return { roomPoint, route };
}

export type RouteGraph = ReturnType<typeof createGraph>;
let graphPromise: Promise<RouteGraph> | undefined;
export function loadGraph() {
  return graphPromise ??= import("./campus-map-graph.json", { with: { type: "json" } }).then(({ default: payload }) => {
    const rows = payload.filter(([key]) => key !== "links") as unknown as GraphRows;
    const bridges = payload.find(([key]) => key === "links")![1] as unknown as Bridge[];
    return createGraph(rows, bridges);
  }).catch((error) => { graphPromise = undefined; throw error; });
}
