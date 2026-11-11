# ADR 0023: The UI server

**Status:** accepted (2026-10-28, project owner: Server-Sent Events, scene differences,
aiohttp).
**Superseded** by [ADR 0027](0027-exported-diagrams-gui-paused.md) (2026-11-10): the UI server and `pernocta serve` are deleted (last in commit `5f0910e`); the long-lived process is the MCP server ([ADR 0028](0028-mcp-server-first.md)). Kept as history.
**Builds on:** [ADR 0007](0007-browser-first-frontend.md) (a local web app served by the
core; one UI protocol), [ADR 0021](0021-views-and-scenes.md) (scenes; a shown view is never
stale), [ADR 0022](0022-layout.md) (layout in the core), api.md §4.13 (revisions and
watching). **Planned in:** [phase 3](../phases/phase-3-gui.md), 3g.

## Context

The web app (phase 3, slice 4) is a thin client: it draws scenes and calls the API. Something
has to serve it, carry its calls to the API, and tell it when what it shows has changed,
whoever changed it: a person in another tab, an agent through the CLI, an edit on disk.

The project owner decided (2026-10-27, 2026-10-28):
- **One server** runs both the core and the layout: one process, no layout service beside
  it.
- **The web app is served over HTTP,** for now on `localhost:8081` (8080 until 2026-10-29, project owner), to a browser on the same
  machine. Serving pernocta as a standard web app to other machines comes later.

## Decision

### 1. One process

`pernocta serve [--port <n>] [--open]` starts one Python process that:
- holds **one session** for the project (api.md §2), with its cache (3b) and revisions (3c);
- **watches** the project's files (`watchfiles`, as `Session.watch` does);
- **computes scenes**, layout included (ADR 0022);
- **serves the web app** and the API, over HTTP, on `127.0.0.1:8081` by default.

A session isn't thread-safe (api.md §2), and layout is CPU-bound Python. So all session work
(requests, change events, and the scenes they lead to) runs on **one worker thread**, one
piece at a time, while an event loop handles connections. Requests then never race one
another, and a slow layout never stalls the event stream: it only queues work behind it.

### 2. The protocol: JSON over HTTP, with Server-Sent Events

Everything is plain HTTP/1.1 (project owner), so the protocol needs nothing a browser,
a proxy or `curl` doesn't already have.

- **Operations:** `POST /api/v0/<operation>`, with the operation's parameters as a JSON
  object, answer with the result's JSON (api.md §4), `"api": 0` included. Operations are
  the API's, one for one (P6): `check`, `get`, `list`, `resolve`, `scene`, `enter`,
  `place`, `follow`, `layout`, `create`, `update`, `remove`, `use_template`,
  `new_requirement`, `read_resource`, `revision`, `changes`. Writes take no `actor`: the
  server's is the person running it (api.md §7).
- **Errors** carry the error's JSON form (api.md §6), with a status code: `UsageError` 400,
  `UnknownReference` 404, `AlreadyExists`, `StaleWrite` and `InvalidChange` 409,
  `ProjectLoadError` 503 (the project doesn't load right now; the next revision says when it
  does), anything else 500.
- **Events:** `GET /api/v0/events?since=<revision>&views=<V-…,…>` is a Server-Sent Events
  stream (`text/event-stream`). It sends:
  - `revision`: each new revision (api.md §4.13), or, if the client was too far behind,
    `{"reset": true}`;
  - `scene`: for each view the stream names that a revision touches (ADR 0021 §6), the
    difference from the scene this stream last sent for it (§3);
  - a comment line every 15 seconds, to keep the connection open.

  A client changes the views it follows by opening a new stream. The browser reconnects
  by itself, and the stream's `id`s are revision numbers, so it resumes where it was
  (`Last-Event-ID`).
- **Static files:** `GET /` and `GET /app/…` serve the web app's built bundle, shipped
  inside the Python package (phase 3, 4a), so a user needs no Node.js. Until slice 4, the
  page says the web app is coming.
- **Versioning:** the API version is in the path, `/api/v0/`, and in every result.

### 3. Scene differences

A scene is keyed by record IDs (ADR 0021 §7), so a difference names what changed by key:

```json
{"view": "V-…", "revision": 12, "mode": "centered", "full": false,
 "boxes": {"set": [{"element": "E-…", …}], "remove": ["E-…"]},
 "ports": {"set": [], "remove": []}, "edges": {"set": [], "remove": [["C-…"]]},
 "regions": {…}, "outlines": {…}, "fallbacks": [], "problems": [], "metrics": {…}}
```

Boxes are keyed by element, ports by port, edges by their connections, regions by their
boxes, outlines by instance; `set` replaces or adds, `remove` takes away. `fallbacks`,
`problems` and `metrics` are sent whole. The first scene a stream sends for a view is
`"full": true`, with everything in `set`. A client applies differences in revision order;
a gap (a reconnection after a reset) is answered with a full scene.

### 4. Security, on one machine

A local server is still a server: other software on the machine, and web pages in the same
browser, can reach it.
- **It binds to 127.0.0.1 only.** If the port is taken, `serve` says so and stops; `--port`
  chooses another.
- **`Host` must be `localhost:<port>` or `127.0.0.1:<port>`**, against DNS rebinding.
- **`Origin`, when a browser sends one, must be the server's own;** requests from other
  pages are refused (403). It sends no CORS headers, and operations require
  `Content-Type: application/json`, which a page elsewhere can't send without a preflight
  the server never answers.
- **No token, for now:** other users of the same machine can reach the port. A token, TLS,
  authentication and users at once come with serving pernocta to other machines.

### 5. Library

The server is built on **aiohttp** (Apache 2.0, project owner): one dependency that is both
an asyncio HTTP server and its test client, with streaming responses for Server-Sent
Events and static files (P4). The worker thread of §1 sits behind it, so the library
never touches the session concurrently.

## Consequences

- **New dependency:** `aiohttp`, with its own (`multidict`, `yarl`, `frozenlist`,
  `aiosignal`, `propcache`, `aiohappyeyeballs`); its test client serves the tests.
- **New code:** `src/pernocta/server/`; `pernocta serve` in the CLI (cli.md); api.md gains
  the HTTP mapping (§2) and scene differences (§3).
- **The MCP server** (after phase 3) reuses the same session, worker and revisions, behind a
  different transport.
- **Not decided here:** the web app itself (slice 4: Svelte 5, 4a), serving to other
  machines, and LSP.

## Decided (2026-10-28, project owner)

1. **Server-Sent Events** carry the updates.
2. **Scene updates are differences.**
3. **aiohttp** serves it.

## Added on implementation (2026-10-28)

- **Differences carry the drawing order.** Boxes are drawn outer first, so the order of a
  scene's items matters; a part whose order changed carries `"order"`, every key in
  drawing order. `pernocta.views.diff` computes and applies differences.
- **`mode`** on the event stream chooses how its views are drawn (the views' default
  otherwise), so a client showing a focused view gets differences of that.
- **A removed view** sends `{"view": …, "removed": true}` once, and is dropped from the
  stream.
- **Refusals** have the error type `Refused`: 403 for a wrong `Host` or `Origin`, 415 for an
  operation without `Content-Type: application/json`. An operation the server doesn't offer
  is a 404, unexpected failures an `InternalError` 500, logged.
- **A scene is computed once per revision** for every stream that follows it, and the
  revision events and scenes a stream sends are computed together, on the worker, so they
  agree.
- **Watching** uses `watchfiles.awatch` on the event loop, on what `Session.watched()`
  names; each change, and each operation, wakes the streams if it made a revision.
  `SIGTERM` stops the server as Ctrl-C does.
- Tests: `tests/test_server.py`, with aiohttp's test client.
