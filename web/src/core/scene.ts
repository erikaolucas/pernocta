// Scenes and their differences (ADR 0023 §3, api.md §9): what the client keeps of a view,
// and how it follows the server's changes. A port of pernocta.views.diff.apply; the shared
// fixtures in tests/fixtures/scene-differences/ hold both to the same results.
import type {
  Box,
  Edge,
  Outline,
  Rect,
  Region,
  Scene,
  SceneDifference,
  ScenePort,
} from "./types";

type Key = string | string[];

interface Part<T> {
  set: T[];
  remove: Key[];
  order?: Key[];
}

function joined(key: Key): string {
  return Array.isArray(key) ? key.join(",") : key;
}

const boxKey = (box: Box): string => box.element;
const portKey = (port: ScenePort): string => port.port;
const edgeKey = (edge: Edge): string => edge.connections.join(",");
const regionKey = (region: Region): string => region.boxes.join(",");
const outlineKey = (outline: Outline): string => outline.instance;

function applyPart<T>(items: readonly T[], change: Part<T>, key: (item: T) => string): T[] {
  const removed = new Set(change.remove.map(joined));
  const kept = new Map<string, T>();
  for (const item of items) if (!removed.has(key(item))) kept.set(key(item), item);
  for (const item of change.set) kept.set(key(item), item); // replaced in place, or added last
  if (change.order === undefined) return [...kept.values()];
  return change.order.map((k) => {
    const item = kept.get(joined(k));
    if (item === undefined) throw new RangeError(`a difference orders ${joined(k)}, which it lacks`);
    return item;
  });
}

/** `scene` with `change` applied; a full difference needs no scene. */
export function applyDifference(scene: Scene | undefined, change: SceneDifference): Scene {
  const base = change.full ? undefined : scene;
  if (!change.full && base === undefined) {
    throw new RangeError(`a difference for ${change.view} came before its scene`);
  }
  return {
    view: change.view,
    name: change.name,
    of: change.of,
    mode: change.mode,
    revision: change.revision,
    boxes: applyPart(base?.boxes ?? [], change.boxes, boxKey),
    regions: applyPart(base?.regions ?? [], change.regions, regionKey),
    outlines: applyPart(base?.outlines ?? [], change.outlines, outlineKey),
    ports: applyPart(base?.ports ?? [], change.ports, portKey),
    edges: applyPart(base?.edges ?? [], change.edges, edgeKey),
    fallbacks: change.fallbacks,
    problems: change.problems,
    metrics: change.metrics,
    names: change.names,
    style: change.style,
  };
}

/** The rectangle around everything a scene draws, in grid units, with a margin. */
export function bounds(scene: Scene, margin = 2): Rect {
  const xs: number[] = [];
  const ys: number[] = [];
  for (const box of scene.boxes) {
    xs.push(box.rect.x, box.rect.x + box.rect.width);
    ys.push(box.rect.y, box.rect.y + box.rect.height);
  }
  for (const edge of scene.edges) {
    for (const point of [...edge.route, ...(edge.end ? [edge.end.point] : [])]) {
      xs.push(point.x);
      ys.push(point.y);
    }
  }
  if (xs.length === 0) return { x: 0, y: 0, width: 1, height: 1 };
  const x = Math.min(...xs) - margin;
  const y = Math.min(...ys) - margin;
  return { x, y, width: Math.max(...xs) + margin - x, height: Math.max(...ys) + margin - y };
}

/** The middle of a route, measured along it: where a bundle's count goes. */
export function midpoint(route: readonly { x: number; y: number }[]): { x: number; y: number } {
  const lengths = route.slice(1).map((p, i) => {
    const q = route[i] ?? p;
    return Math.abs(p.x - q.x) + Math.abs(p.y - q.y);
  });
  let left = lengths.reduce((a, b) => a + b, 0) / 2;
  for (const [i, length] of lengths.entries()) {
    const a = route[i];
    const b = route[i + 1];
    if (a === undefined || b === undefined) break;
    if (left <= length && length > 0) {
      const t = left / length;
      return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
    }
    left -= length;
  }
  return route[0] ?? { x: 0, y: 0 };
}
