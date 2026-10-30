import { describe, expect, it } from "vitest";
import { badges } from "../../src/core/badges";
import { midpoint } from "../../src/core/scene";
import type { Box } from "../../src/core/types";

function box(found: Box["badges"]): Box {
  return { badges: found } as Box;
}

describe("badges", () => {
  it("are none for a plain box", () => {
    expect(badges(box({}), {})).toEqual([]);
  });

  it("say everything, in order, in short marks", () => {
    const found = badges(
      box({
        findings: { error: 12, info: 1 },
        lifecycle_status: "proposed",
        templates: ["c4:E-1"],
        requirements: 3,
        elsewhere: ["E-2"],
        also_in: ["E-3"],
      }),
      { "E-2": "quakelog.store" },
    );
    expect(found.map((b) => b.mark)).toEqual(["9+", "1", "P", "T", "R3", "↗", "⧉"]);
    expect(found.every((b) => b.mark.length <= 2)).toBe(true);
    expect(found.find((b) => b.key === "elsewhere")?.title).toBe("also inside quakelog.store");
    expect(found.find((b) => b.key === "also_in")?.title).toContain("E-3"); // unnamed: its ID
    expect(found[0]?.title).toBe("12 errors");
  });
});

describe("midpoints", () => {
  it("lie halfway along a route", () => {
    expect(midpoint([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 10 }])).toEqual({ x: 10, y: 0 });
    expect(midpoint([{ x: 0, y: 0 }, { x: 4, y: 0 }])).toEqual({ x: 2, y: 0 });
  });
});
