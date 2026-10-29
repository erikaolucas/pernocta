// The shared fixtures (ADR 0024 §4): the web app applies each difference as the core does.
import { readdirSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { applyDifference, bounds } from "../../src/core/scene";
import type { Scene, SceneDifference } from "../../src/core/types";

const directory = new URL("../../../tests/fixtures/scene-differences/", import.meta.url);
const names = readdirSync(directory).filter((name) => name.endsWith(".json"));

interface Fixture {
  old: Scene;
  difference: SceneDifference;
  new: Scene;
}

describe("scene differences", () => {
  it("has the shared fixtures", () => {
    expect(names.length).toBeGreaterThanOrEqual(4);
  });

  it.each(names)("%s", (name) => {
    const fixture = JSON.parse(readFileSync(new URL(name, directory), "utf8")) as Fixture;
    expect(applyDifference(fixture.old, fixture.difference)).toEqual(fixture.new);
    // Order is drawing order: compare it exactly, not only as sets.
    const keys = (scene: Scene) => scene.boxes.map((box) => box.element);
    expect(keys(applyDifference(fixture.old, fixture.difference))).toEqual(keys(fixture.new));
  });

  it("starts from a full difference alone, and refuses a partial one without a scene", () => {
    const fixture = JSON.parse(
      readFileSync(new URL(names[0] ?? "", directory), "utf8"),
    ) as Fixture;
    const full: SceneDifference = {
      ...fixture.difference,
      full: true,
      boxes: { set: fixture.new.boxes, remove: [] },
      regions: { set: fixture.new.regions, remove: [] },
      outlines: { set: fixture.new.outlines, remove: [] },
      ports: { set: fixture.new.ports, remove: [] },
      edges: { set: fixture.new.edges, remove: [] },
    };
    expect(applyDifference(undefined, full)).toEqual(fixture.new);
    expect(() => applyDifference(undefined, fixture.difference)).toThrow(RangeError);
  });

  it("bounds what is drawn", () => {
    const fixture = JSON.parse(
      readFileSync(new URL(names[0] ?? "", directory), "utf8"),
    ) as Fixture;
    const area = bounds(fixture.new, 0);
    for (const box of fixture.new.boxes) {
      expect(box.rect.x).toBeGreaterThanOrEqual(area.x);
      expect(box.rect.x + box.rect.width).toBeLessThanOrEqual(area.x + area.width);
    }
  });
});
