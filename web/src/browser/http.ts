// The browser's side of the API: fetch for operations, EventSource for the stream.
import type { Transport } from "../core/api";
import { parseEvent, type ServerEvent } from "../core/events";

/** The API's base URL: a setting, so that a page served elsewhere (Electron, later) can
 * name its server (ADR 0024 §2). */
export const API_BASE = new URL("/api/v0/", window.location.href).href;

export const transport: Transport = async (operation, params) => {
  const response = await fetch(new URL(operation, API_BASE), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  return { status: response.status, body: await response.json().catch(() => null) };
};

export type Connection = "connecting" | "live" | "reconnecting";

/** Opens the stream at `path`; the browser reconnects by itself. Returns a closer. */
export function listen(
  path: string,
  receive: (event: ServerEvent) => void,
  status: (connection: Connection) => void = () => undefined,
): () => void {
  const source = new EventSource(new URL(path, API_BASE));
  source.addEventListener("open", () => status("live"));
  source.addEventListener("error", () => status("reconnecting"));
  for (const name of ["revision", "scene"]) {
    source.addEventListener(name, (message) => {
      const event = parseEvent(name, (message as MessageEvent<string>).data);
      if (event !== null) receive(event);
    });
  }
  return () => source.close();
}
