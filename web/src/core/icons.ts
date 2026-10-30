// Kinds' icons (ADR 0024 §7): SVG from packs, read once each and drawn as images, never
// inserted into the page, so an icon can't run script.
import type { Api } from "./api";

interface Resource {
  mime_type: string;
  text: string;
}

export class Icons {
  readonly #api: Api;
  readonly #loading = new Map<string, Promise<string | null>>();

  constructor(api: Api) {
    this.#api = api;
  }

  /** A `data:` URL for the icon at `uri`, or null if it can't be read. */
  load(uri: string): Promise<string | null> {
    let found = this.#loading.get(uri);
    if (found === undefined) {
      found = this.#api.call<Resource>("read_resource", { uri }).then((outcome) =>
        outcome.ok && outcome.value.mime_type === "image/svg+xml"
          ? `data:image/svg+xml,${encodeURIComponent(outcome.value.text)}`
          : null,
      );
      this.#loading.set(uri, found);
    }
    return found;
  }
}
