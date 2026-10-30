import { describe, expect, it } from "vitest";
import { crumbs, formatPlace, parentRef, parsePlace } from "../../src/core/navigation";
import type { Scene } from "../../src/core/types";

function sceneOf(path: string | null): Scene {
  return { of: path === null ? null : { element: "E-1", path } } as Scene;
}

describe("places", () => {
  it("round-trips through the hash", () => {
    for (const place of [{}, { view: "V-ABC" }, { view: "V-ABC", mode: "focused" as const, select: "E-1" }]) {
      expect(parsePlace(formatPlace(place))).toEqual(place);
    }
    expect(formatPlace({ view: "V-1", mode: "centered" })).toBe("#/view/V-1?mode=centered");
  });

  it("ignores what it doesn't know", () => {
    expect(parsePlace("#/view/V-1?mode=sideways&x=1")).toEqual({ view: "V-1" });
    expect(parsePlace("")).toEqual({});
    expect(parsePlace("#/elsewhere")).toEqual({});
  });

  it("leads down from the root, and up one level", () => {
    expect(crumbs(sceneOf("quakelog.sync")).map((c) => [c.label, c.ref])).toEqual([
      ["root", undefined],
      ["quakelog", "quakelog"],
      ["sync", "quakelog.sync"],
    ]);
    expect(parentRef(sceneOf("quakelog.sync"))).toBe("quakelog");
    expect(parentRef(sceneOf("quakelog"))).toBeUndefined();
    expect(parentRef(sceneOf(null))).toBeNull();
  });
});
