// The event stream (api.md §9): revisions, and scene differences for the views it follows.
import { applyDifference } from "./scene";
import type { RevisionResult, Scene, SceneDifference } from "./types";
import type { Mode } from "./api";

export type ServerEvent =
  | { kind: "revision"; revision: RevisionResult }
  | { kind: "reset"; current: number }
  | { kind: "scene"; change: SceneDifference }
  | { kind: "removed"; view: string };

/** One message of the stream, by its event name and data; null for one this client
 * doesn't know, which it ignores. */
export function parseEvent(name: string, data: string): ServerEvent | null {
  const body = JSON.parse(data) as Record<string, unknown>;
  if (name === "revision") {
    if (body["reset"] === true) return { kind: "reset", current: body["current"] as number };
    return { kind: "revision", revision: body as unknown as RevisionResult };
  }
  if (name === "scene") {
    if (body["removed"] === true) return { kind: "removed", view: body["view"] as string };
    return { kind: "scene", change: body as unknown as SceneDifference };
  }
  return null;
}

/** The stream's path, relative to the API's base. */
export function eventsPath(views: readonly string[], mode?: Mode): string {
  const query: string[] = [];
  if (views.length > 0) query.push(`views=${encodeURIComponent(views.join(","))}`);
  if (mode !== undefined) query.push(`mode=${mode}`);
  return query.length === 0 ? "events" : `events?${query.join("&")}`;
}

/** The scenes a client shows, kept current by the stream's events. */
export class Scenes {
  readonly scenes = new Map<string, Scene>();
  revision = 0;
  /** Why the project doesn't load, while it doesn't; the scenes are the last good ones. */
  problems: string[] = [];

  /** Applies an event; returns the view whose scene changed, if one did. */
  receive(event: ServerEvent): string | null {
    switch (event.kind) {
      case "revision":
        this.revision = event.revision.revision;
        this.problems = event.revision.loadable
          ? []
          : event.revision.problems.map((problem) => problem.message);
        return null;
      case "reset":
        this.revision = event.current;
        return null;
      case "scene": {
        const view = event.change.view;
        this.scenes.set(view, applyDifference(this.scenes.get(view), event.change));
        return view;
      }
      case "removed":
        this.scenes.delete(event.view);
        return event.view;
    }
  }
}
