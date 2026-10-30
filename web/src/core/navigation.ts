// Where the app is (ADR 0024 §1): a view, how it is drawn, and what is selected, as a hash
// route (#/view/V-…?mode=focused&select=E-…), so that the browser's history is the app's
// and every place has a link.
import type { Mode } from "./api";
import type { Scene } from "./types";

export interface Place {
  view?: string; // none: the root view
  mode?: Mode;
  select?: string;
}

const MODES: readonly string[] = ["centered", "focused"];

export function parsePlace(hash: string): Place {
  const text = hash.startsWith("#") ? hash.slice(1) : hash;
  const [path = "", query = ""] = text.split("?", 2);
  const place: Place = {};
  const match = /^\/view\/([A-Za-z0-9-]+)$/.exec(path);
  if (match?.[1] !== undefined) place.view = match[1];
  for (const pair of query.split("&")) {
    const [key, raw = ""] = pair.split("=", 2);
    const value = decodeURIComponent(raw);
    if (key === "mode" && MODES.includes(value)) place.mode = value as Mode;
    if (key === "select" && value !== "") place.select = value;
  }
  return place;
}

export function formatPlace(place: Place): string {
  const query: string[] = [];
  if (place.mode !== undefined) query.push(`mode=${place.mode}`);
  if (place.select !== undefined) query.push(`select=${encodeURIComponent(place.select)}`);
  const path = place.view === undefined ? "#/" : `#/view/${place.view}`;
  return query.length === 0 ? path : `${path}?${query.join("&")}`;
}

export interface Crumb {
  label: string;
  ref: string | undefined; // what to enter; undefined: the root view
}

/** The way down to a scene's element: the root view, then each ancestor on its path. */
export function crumbs(scene: Scene): Crumb[] {
  const found: Crumb[] = [{ label: "root", ref: undefined }];
  if (scene.of === null) return found;
  const parts = scene.of.path.split(".");
  parts.forEach((label, index) => {
    found.push({ label, ref: parts.slice(0, index + 1).join(".") });
  });
  return found;
}

/** The view to go up to: the element above this view's, or the root. Null at the root. */
export function parentRef(scene: Scene): string | undefined | null {
  if (scene.of === null) return null;
  const parts = scene.of.path.split(".");
  return parts.length > 1 ? parts.slice(0, -1).join(".") : undefined;
}
