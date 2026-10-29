import { describe, expect, it } from "vitest";
import { eventsPath, parseEvent, Scenes } from "../../src/core/events";

describe("the event stream", () => {
  it("parses what the server sends", () => {
    expect(parseEvent("revision", '{"api": 0, "reset": true, "current": 7}')).toEqual({
      kind: "reset",
      current: 7,
    });
    expect(parseEvent("scene", '{"view": "V-1", "removed": true}')).toEqual({
      kind: "removed",
      view: "V-1",
    });
    expect(parseEvent("later", "{}")).toBeNull();
  });

  it("names the views it follows", () => {
    expect(eventsPath([])).toBe("events");
    expect(eventsPath(["V-1", "V-2"], "focused")).toBe("events?views=V-1%2CV-2&mode=focused");
  });

  it("forgets a removed view", () => {
    const scenes = new Scenes();
    expect(scenes.receive({ kind: "removed", view: "V-1" })).toBe("V-1");
    expect(scenes.receive({ kind: "reset", current: 3 })).toBeNull();
    expect(scenes.revision).toBe(3);
  });
});
