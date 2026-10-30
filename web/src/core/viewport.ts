// Pan and zoom (ADR 0024 §1): one transform on the drawing. Scenes are in grid units; a
// viewport maps them to the page's pixels: pixel = unit × grid × zoom + offset.
import type { Rect } from "./types";

export interface Viewport {
  x: number; // offset, pixels
  y: number;
  zoom: number; // 1 is 100%: one grid unit is `grid` pixels
}

export interface Size {
  width: number;
  height: number;
}

export const MIN_ZOOM = 0.1;
export const MAX_ZOOM = 4;
const FIT_MARGIN = 24; // pixels around a fitted scene

function clamp(zoom: number): number {
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom));
}

/** The viewport that shows `area` whole and centred in `size`, at 100% at most. */
export function fit(area: Rect, size: Size, grid: number): Viewport {
  const width = Math.max(1, size.width - 2 * FIT_MARGIN);
  const height = Math.max(1, size.height - 2 * FIT_MARGIN);
  const zoom = clamp(Math.min(1, width / (area.width * grid), height / (area.height * grid)));
  const scale = grid * zoom;
  // Whole pixels, so that one-pixel lines stay sharp.
  return {
    x: Math.round((size.width - area.width * scale) / 2 - area.x * scale),
    y: Math.round((size.height - area.height * scale) / 2 - area.y * scale),
    zoom,
  };
}

/** Zoomed by `factor` about a point of the page, which stays where it is. */
export function zoomAt(view: Viewport, at: { x: number; y: number }, factor: number): Viewport {
  const zoom = clamp(view.zoom * factor);
  const ratio = zoom / view.zoom;
  return { x: at.x - (at.x - view.x) * ratio, y: at.y - (at.y - view.y) * ratio, zoom };
}

export function panBy(view: Viewport, dx: number, dy: number): Viewport {
  return { ...view, x: view.x + dx, y: view.y + dy };
}

/** The SVG transform that draws grid units at this viewport. */
export function transform(view: Viewport, grid: number): string {
  return `translate(${view.x} ${view.y}) scale(${grid * view.zoom})`;
}

/** The viewport moved as little as needed to keep `keep` pixels of `area` on screen (all
 * of it, if it is smaller), so the drawing can't be scrolled away. */
export function contain(view: Viewport, area: Rect, size: Size, grid: number, keep = 48): Viewport {
  const scale = grid * view.zoom;
  const shift = (offset: number, start: number, length: number, screen: number): number => {
    const low = offset + start * scale;
    const high = low + length * scale;
    const need = Math.min(keep, high - low, screen);
    if (high < need) return offset + (need - high);
    if (low > screen - need) return offset - (low - (screen - need));
    return offset;
  };
  return {
    x: shift(view.x, area.x, area.width, size.width),
    y: shift(view.y, area.y, area.height, size.height),
    zoom: view.zoom,
  };
}

/** Partway from one viewport to another, `t` from 0 to 1. The zoom changes at an even
 * rate (geometrically) about the one point of the scene that both viewports show at the
 * same place on screen; without a change of zoom, the view slides. */
export function between(from: Viewport, to: Viewport, t: number, grid: number): Viewport {
  if (Math.abs(to.zoom - from.zoom) < 1e-9) {
    return { x: from.x + (to.x - from.x) * t, y: from.y + (to.y - from.y) * t, zoom: from.zoom };
  }
  const zoom = from.zoom * Math.pow(to.zoom / from.zoom, t);
  const delta = grid * (from.zoom - to.zoom);
  // The fixed point, in scene units: from.x + p·grid·from.zoom = to.x + p·grid·to.zoom.
  const px = (to.x - from.x) / delta;
  const py = (to.y - from.y) / delta;
  return {
    x: from.x + px * grid * (from.zoom - zoom),
    y: from.y + py * grid * (from.zoom - zoom),
    zoom,
  };
}

/** Eases an animation in and out. */
export function ease(t: number): number {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}
