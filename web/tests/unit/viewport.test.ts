import { describe, expect, it } from "vitest";
import { between, contain, fit, MAX_ZOOM, panBy, transform, zoomAt } from "../../src/core/viewport";

describe("the viewport", () => {
  it("fits a scene whole and centred, never above 100%", () => {
    const small = fit({ x: 0, y: 0, width: 10, height: 5 }, { width: 1000, height: 800 }, 8);
    expect(small.zoom).toBe(1);
    expect(small.x).toBe((1000 - 80) / 2);
    const large = fit({ x: -10, y: 0, width: 400, height: 100 }, { width: 848, height: 800 }, 8);
    expect(large.zoom).toBeCloseTo(800 / 3200);
    expect(Math.abs(large.x + -10 * 8 * large.zoom - 24)).toBeLessThanOrEqual(0.5); // at the margin
    expect(Number.isInteger(large.x) && Number.isInteger(large.y)).toBe(true);
  });

  it("zooms about a point, which stays put", () => {
    const view = { x: 10, y: 20, zoom: 1 };
    const zoomed = zoomAt(view, { x: 110, y: 70 }, 2);
    expect(zoomed.zoom).toBe(2);
    // The scene point under (110, 70) is the same before and after.
    expect((110 - view.x) / view.zoom).toBeCloseTo((110 - zoomed.x) / zoomed.zoom);
    expect((70 - view.y) / view.zoom).toBeCloseTo((70 - zoomed.y) / zoomed.zoom);
    expect(zoomAt(view, { x: 0, y: 0 }, 1000).zoom).toBe(MAX_ZOOM);
  });

  it("pans, and writes one transform", () => {
    expect(panBy({ x: 1, y: 2, zoom: 1 }, 3, -4)).toEqual({ x: 4, y: -2, zoom: 1 });
    expect(transform({ x: 4, y: -2, zoom: 0.5 }, 8)).toBe("translate(4 -2) scale(4)");
  });
});

describe("animation and containment", () => {
  it("goes from one viewport to the other", () => {
    const from = { x: 10, y: 20, zoom: 1 };
    const to = { x: -300, y: 40, zoom: 2.5 };
    expect(between(from, to, 0, 8)).toEqual(from);
    const end = between(from, to, 1, 8);
    expect(end.x).toBeCloseTo(to.x);
    expect(end.y).toBeCloseTo(to.y);
    expect(end.zoom).toBeCloseTo(to.zoom);
    expect(between(from, { ...from, x: 110 }, 0.5, 8)).toEqual({ x: 60, y: 20, zoom: 1 });
  });

  it("keeps some of the drawing on screen", () => {
    const area = { x: 0, y: 0, width: 100, height: 50 }; // 800 × 400 pixels at 100%
    const size = { width: 1000, height: 600 };
    const gone = contain({ x: -5000, y: 3000, zoom: 1 }, area, size, 8);
    expect(gone.x + 800).toBe(48); // its right edge 48 pixels in
    expect(gone.y).toBe(600 - 48); // its top edge 48 pixels from the bottom
    const fine = { x: 100, y: 100, zoom: 1 };
    expect(contain(fine, area, size, 8)).toEqual(fine);
  });
});
