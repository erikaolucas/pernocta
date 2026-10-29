// The API's operations over HTTP (api.md §9). How requests travel is a Transport, so this
// module knows nothing of the browser.
import type { ApiError, EnterResult, ErrorBody, RevisionResult, SceneResult } from "./types";

export interface Answer {
  status: number;
  body: unknown;
}

/** Sends one operation and its parameters; rejects only when nothing came back. */
export type Transport = (operation: string, params: Record<string, unknown>) => Promise<Answer>;

export type Outcome<T> =
  | { ok: true; value: T }
  | { ok: false; status: number; error: ErrorBody };

export type Mode = "centered" | "focused";

export class Api {
  readonly #transport: Transport;

  constructor(transport: Transport) {
    this.#transport = transport;
  }

  async call<T>(operation: string, params: Record<string, unknown> = {}): Promise<Outcome<T>> {
    let answer: Answer;
    try {
      answer = await this.#transport(operation, params);
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : String(reason);
      return { ok: false, status: 0, error: { type: "Unreachable", message } };
    }
    if (answer.status === 200) return { ok: true, value: answer.body as T };
    const error = (answer.body as Partial<ApiError> | null)?.error;
    return {
      ok: false,
      status: answer.status,
      error: error ?? { type: "Unknown", message: `the server answered ${answer.status}` },
    };
  }

  enter(ref?: string): Promise<Outcome<EnterResult>> {
    return this.call("enter", ref === undefined ? {} : { ref });
  }

  scene(view: string, mode?: Mode): Promise<Outcome<SceneResult>> {
    return this.call("scene", mode === undefined ? { view } : { view, mode });
  }

  revision(): Promise<Outcome<RevisionResult>> {
    return this.call("revision");
  }
}
