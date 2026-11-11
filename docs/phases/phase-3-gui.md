# Phase 3: The GUI

> **Paused (2026-11-10)** by [ADR 0027](../decisions/0027-exported-diagrams-gui-paused.md).
> Views are exported to LikeC4 and Mermaid; the custom GUI's code (layout, scenes, the UI
> server, the web app) was deleted and is in git history, last in commit `5f0910e`. Steps
> 3a–3d (installing packs, the session cache, change notifications, kinds and types in the
> API) remain in use by the MCP server ([ADR 0028](../decisions/0028-mcp-server-first.md)).
> Containment is a tree again ([ADR 0026](../decisions/0026-tree-model-and-instance-records.md)),
> so the Euler drawing below no longer applies. When a GUI resumes, its layout is adopted,
> not built. The plan below is kept as history.

**Status:** planned (2026-10-27, project owner; revised the same day: Euler containment,
centering and focusing, curated views, no graph libraries, Svelte; localhost:8081);
not started. · **Depends on:** slices 1
and 2 (the core, the CLI, authoring, reading code) · **Overlaps:** phase 2, whose MCP
server, SCIP, integrations and measurement continue alongside or after it · **Feeds:**
phase 4 (the import assistant and forward workflow)

## Goal

A person can see and work on a pernocta model. Today the model is only reachable through
the CLI, which shows one record at a time, so nobody can see the structure. This phase
builds the first-class GUI that [ADR 0007](../decisions/0007-browser-first-frontend.md)
decides on: a local web app served by the core, which draws the views of a model, keeps
each view's layout stable while the model changes underneath it, shows drift and
requirements on it, and edits the model through the same API as the CLI (P6).

Two slices:
- **Slice 3, the core for a GUI:** views and scenes, layout, a long-lived session with
  caching and change notifications, kinds and types in the API, and the UI server. All of
  it is Python, deterministic (P7), and testable without a browser.
- **Slice 4, the web app:** a thin client that draws the scenes the core computes and
  calls the API.

## What changes from earlier plans

- **The Mermaid exporter is deprioritised.** Mermaid's subgraphs nest as a tree, and
  containment is a graph (an element may have several parents, ADR 0017 §7), which views
  draw as overlapping boxes (3e).
- **The old slice 3** (core-architecture §6a) is spread out:
  - The in-memory cache of slice 3 is the first step towards the SQLite working store
    (ADR 0001), which follows when one process's cache is no longer enough.
  - The code index stays in memory and is cached per file. Persisting it waits with the
    working store; SCIP and the edges it gives (D2, D3) stay in phase 2.
  - The MCP server comes after this phase, with the rest of phase 2 (project owner). It
    reuses the long-lived session, caching and change notifications (as MCP resource
    subscriptions) that slice 3 builds.
  - The JSON pack, the integration runner and the change journal wait until a test
    project needs them.
- **The old phase 3** (LLM-assisted import, requirement inference) becomes phase 4.
- **The old phase 4** (a VS Code extension) is replaced: VS Code becomes the first host
  that embeds the web app (ADR 0007 §2), as an integration under P5, after this phase.
- **Slice 2's last step, quakelog,** becomes this phase's acceptance test: quakelog is
  modelled forward with the GUI and the CLI together (exit criteria).
- **Batch writes** (several changes applied as one) stay deferred. Moving many elements
  at once doesn't need them: positions belong to one view record, so one `place` call
  moves them all.
- **No graph or diagram libraries** (project owner): layout, routing, rendering, and pan
  and zoom are pernocta's own, since they will gain features no library plans for.

## Slice 3: the core for a GUI

### 3a. Installing packs (done 2026-10-27)

`pernocta pack install <dir>` (api.md §4.12), so that a person can use the Python pack
without `--packs-dir`.

### 3b. Caching in a long-lived session (done 2026-10-27)

*Done:* `src/pernocta/files.py` records what each load reads, lists and checks, and
memoizes parsing by content (model and template files, requirements, packs, pack code
and code definitions); `tests/test_cache.py` holds the property test; `tools/bench_session.py`
measures synthetic projects from `tests/synthetic.py`. Measured on 2026-10-27: an
operation on an unchanged project takes 0.35 ms at 100 elements and 1 ms at 1000; after a
one-file edit, 10 ms at 100 elements and 138 ms at 1000 (the edited file holding all 1000
elements, the worst case).

Every API call reloads the project and its packs and re-reads every file a language pack
includes. A GUI calls the API many times a second, so a session keeps what it has read
(api.md §2 already allows this "behind the same interface").

- **Keyed by content.** Each file is fingerprinted by path, size and modification time,
  then by its SHA-256 when those change. What is derived from one file is cached by its
  hash: the records it holds, a requirement's front matter and headings, a code file's
  definitions (with the scheme's pack hash and settings in the key). Configuration, the
  lock, the packs directory and loaded packs (by tree hash) are cached likewise.
- **Checks are recomputed** from cached parts on each revision. Making them incremental
  waits until measurement shows it is needed.
- **The rule:** a cached answer equals a fresh load, byte for byte. A property test
  applies random edits (to model files, requirements, code and packs) and compares the
  cached session with a fresh one after each.
- **Budgets,** measured on quakelog, the spec example and synthetic projects of 100 and
  1000 elements: an operation on an unchanged project under 50 ms; after a one-file edit,
  under 300 ms for quakelog's size.
- The CLI keeps opening a session per command; a cache on disk, shared by processes, is
  the working store's job, later.

### 3c. Change notifications (done 2026-10-27)

*Done:* revisions in `src/pernocta/api/revisions.py`, watching in `Session.watch`
(api.md §4.13), `tests/test_revisions.py`. One simplification of the plan below: while the
project doesn't load, operations raise `ProjectLoadError` rather than serving the last good
model, and a client keeps showing what it had; the session still compares the next good
load with the last good one.

A GUI must show what changes on disk: a `git checkout`, an agent's edit through the CLI
or MCP, a hand-edited requirement, code being written.

- **Watching** uses `watchfiles` (Rust's `notify`, MIT; P4): the `pernocta/` directory,
  the files the language packs include, the packs directory and the grammar cache.
- **Revisions.** Events are gathered until 100 ms pass without one, then the session
  reloads through its cache and, if anything changed, starts a new revision with a diff:
  the files changed, the records added, changed and removed, and the findings added and
  resolved (compared without lines, as writes already do, api.md §4.9). Writes made
  through the session start a revision at once; the watcher ignores files whose content
  the cache already has.
- **A project that stops loading** (a merge conflict, a half-written file) gives an
  `unloadable` revision with its problems. The last good model stays available, marked
  stale, so the GUI can keep drawing it.
- **API:** `Session.revision()`, `Session.changes(since)` and `Session.watch()`, which
  yields revisions. The UI server pushes them (3g), and the MCP server can turn them into
  resource-update notifications.

### 3d. Kinds and types in the API (done 2026-10-27)

*Done:* api.md §4.14, `src/pernocta/api/names.py`, the uses recorded by the registry's
name checks, and writes of the project's kinds and types; `tests/test_names.py`.

A GUI needs legends, palettes, icons and descriptions of kinds, and authoring needs the
project's own kinds and types.

- **References** for registry names need a prefix, since `c4.component` could also be an
  element path: `kind:c4.component`, `type:custom.event`, `domain:python`.
- **`get` and `list`** for `kind`, `type` and `domain`, from the project and its packs,
  with where each comes from, what refines it, what uses it, and its icon.
- **Resources:** `pernocta://kind/{name}`, `pernocta://type/{name}`, and
  `pernocta://icon/{kind}` (`image/svg+xml`, the icon K1 has already checked).
- **Writes** to the project's own kinds and types through `create`, `update` and
  `remove`, keyed by name; removing one that is used is refused, naming the uses, as for
  records (api.md §4.9).

### 3e. Views and scenes (ADR, record-format revision 11)

*Decided* in [ADR 0021](../decisions/0021-views-and-scenes.md) (accepted 2026-10-27);
where the two differ, the ADR is current. *Done (2026-10-28):* 3e.1, the view
record (record-format revision 11, D7, S4, S10, `src/pernocta/views/`); 3e.2, the
structure of a scene before geometry (`views/structure.py`); and 3e.3, scenes
(`views/scene.py`) and the operations on views (`api/viewing.py`, api.md §4.15, cli.md
§5.8), with a stand-in for the layout (`views/geometry.py`) that 3f replaces behind the
same interface.

What a view shows, and how. A **scene** is a view computed into positioned shapes: the
core decides everything, and a frontend only draws it (ADR 0007).

**Curated views are the base** (project owner). A view lists what it draws; everything
else about views is built on that, for convenience. Curated views are also what graphics
will be exported from, later.

**Two ways to draw a view** (project owner). A view may be *of* an element, and an element
may have several views. Each view can be drawn either way:
- **Centered:** the element is drawn, filling most of the screen, with its ports on its
  boundary and what the view draws inside it. Its ports' external connections are drawn
  dotted, leading out of it. It shows the element in context, up close. **Entering** an
  element (a click, or a hotkey) centers it, so centering is the primary way in.
- **Focused:** the element is context only: it isn't drawn, nor are its ports. What is
  inside it fills the view, and connections that leave it are drawn dotted, leading out
  of the view. It shows the systems within the element, with the element itself out of
  consideration. How the GUI reaches the focused drawing is decided in slice 4.
- **The root view** is of no element: it draws the top-level elements, and can only be
  focused.
- **Dotted external connections end in a node** a person can act on. What it does is
  decided in slice 4; candidates are switching to the view of what it connects to, adding
  that element to the current view, and selecting the element or port.
- **Depth depends on the view:** most draw one or two levels below the element they are
  of; deeper levels are collapsed, and can be expanded in place.
- **An element is created only in a view of its parent** (project owner), and becomes part
  of that view. So views stay shallow in ordinary work, and small, which matters for slow
  machines too (4a).
- A view created when an element is first entered is laid out and pinned at once (3f).

**Several parents are drawn as an Euler diagram** (project owner). When a view draws two
or more parents of one element, their boxes overlap, and the element sits where they
overlap, inside each of its parents and outside every other box.
- **Parents that share a child overlap even when the child isn't drawn** (project owner),
  for example below the view's depth. So do parents whose descendants share one: expanding
  them later must find the overlap already there, not rearrange the view.
- **Boxes are rectangles,** so the overlap of two boxes is a rectangle. Parents that
  pairwise share children always have a common region (Helly's property of axis-parallel
  rectangles), which stays empty unless some element has all of them as parents.
- **Overlap means sharing:** two boxes overlap only where they share a descendant.
- **A child with a parent outside the view** (centering P draws C, which is also in Q, and
  Q isn't drawn) carries a badge naming Q, which leads to it (project owner).
- **When no drawing exists,** or none is found (3f), the scene reports it, naming the
  element and its parents, and falls back for that element: it is drawn in one parent,
  with a badge naming the others, and each parent that misses it shows a link to it. The
  problem belongs to the view, not the model, so `check` doesn't report it.
- In practice, several parents should be rare: a feature that works within two or more
  distinct systems, possibly bridging them.

**What a view record holds.** Today `elements` and `positions` (record-format §3.4).
Proposed:

| Field | Meaning |
|---|---|
| `elements` | The elements the view draws: the curated base. Elements created in the view are added to it |
| `of` | The element the view is of; absent for the root view and for curated views of no element. Whether it is drawn centered or focused is the GUI's choice, not the record's, so both drawings share one arrangement |
| `depth` | For a view of an element: how many levels below it are drawn, in addition to `elements` (default 1). Children created later appear without being listed |
| `expanded` | Elements whose children are drawn below the depth, for reading |
| `hidden` | Elements not drawn, though the depth would draw them |
| `positions` | `{ element, x, y }` in grid units, relative to the smallest drawn box that contains all the element's drawn parents (the view itself if none), so moving a box moves what is only inside it |

- **Instance roots** are hidden by default (ADR 0017 §7); their members carry a badge
  naming the template, and a view may show an instance as an outline.
- **Rendering:** elements are rectangles, with their kind's icon in the upper right
  corner. Ports sit on their element's boundary, inputs and outputs on opposite sides by
  default. A collapsed element shows the ports it exposes (ADR 0013, ADR 0017 §7), and
  connections from inside it end there.
- **Badges** from the rest of the model: findings by severity (drift, D9, conformance),
  `lifecycle_status`, requirements satisfied, and the fallback's other parents.
- **Box sizes are the layout's** (project owner), chosen from content: a leaf from its
  label, icon and ports; a parent from its contents, including the overlaps it keeps for
  children it shares. The view stores each box's rectangle, so sizes are stable too; a box
  grows when its content needs more room, and shrinks only when the view is laid out again
  (ADR 0022). Text is measured with the metrics of the font the web app ships, so the core
  knows sizes exactly and every renderer agrees.

**API:** `Session.scene(view)` gives the scene: boxes (reference, rectangle, label, kinds,
icon, badges), ports (side, position, direction), edges (connection, kinds, route as
points, label), fallbacks and the problems that caused them, and the layout's metrics.
`Session.place(view, moves)` writes positions (snapped to the grid);
`Session.layout(view, scope)` lays out a selection, or the whole view, again. The CLI gets
`view add|edit|remove|show`, where `show` prints the scene as JSON.

### 3f. Layout (ADR)

*Decided* in [ADR 0022](../decisions/0022-layout.md) (accepted 2026-10-27); where the two
differ, the ADR is current. *Done (2026-10-28):* `src/pernocta/layout/` (ordering, levels,
placement and pushing, clusters, routing) behind `views/geometry.py`; budgets and the ELK
yardstick in `tools/`, thresholds in `tests/test_layout.py`. ADR 0022's "Added on
implementation" lists what differs and what is left: chiefly, about three times ELK's
crossings on random graphs.

Two requirements, from the project owner:
- **A view stays as the user arranged it.** Moving elements around must survive later
  changes to the model.
- **New views get a good default layout:** few connection crossings, and no connections
  that are much longer or much shorter than the others.

**Stability rules:**
1. **A position written in the view is never changed by layout.** Pinned elements stay
   where they are, whatever is added or removed around them.
2. **A view is laid out and pinned when it is created** (project owner). Laying it out
   again is the same routine, kept separate, run when the user asks.
3. **New elements are placed incrementally:** an element without a position is placed
   with the pinned ones fixed, near its connected neighbours or, if it has none, in the
   nearest free space in its parent. Adding one element never moves another.
4. **Removing an element leaves its space empty.** Nothing reflows.
5. **When a box must grow** (a parent gains a child), boxes it would overlap are pushed
   by the smallest translation that clears them, keeping their order. That is the one
   case where pinned elements move, and the scene says which moved.
6. **Moving a parent that shares children moves its whole cluster** (project owner): every
   box that overlaps it through shared children, and what they contain, moves with it.
7. **Positions are snapped to a grid,** so small nudges don't make noisy diffs.
8. **Deterministic:** the same model and view give the same scene, byte for byte, on
   every machine. Ties are broken by ID; any randomness is seeded from the view's ID.

**Containment first.** Parents that share children form clusters, usually of two or
three boxes. For each, the layout decides how their boxes overlap: an order of their
edges along each axis such that every shared child has a region of its own. Deciding
this exactly is hard in general (it is of the same family as recognising graphs of
boxicity 2, which is NP-complete), but clusters are small: below a size limit the search
is exact, so the scene can say a drawing is impossible; above it, the search is bounded,
and the scene says only that none was found. Either way the fallback of 3e applies, to as
few elements as possible.

**The default layout** then works bottom-up: each expanded element's contents are laid
out first, which gives its size, then the level above, with the clusters' overlaps as
constraints. One level is laid out in two stages:
1. **A layered start** (the Sugiyama framework): break cycles (Eades' heuristic), assign
   layers along the direction of flow, reduce crossings by barycenter sweeps with ports'
   order taken into account, and assign coordinates (Brandes and Köpf). Edges from and to
   the parent's boundary ports are anchored on its sides. Unconnected groups are
   packed beside each other.
2. **Refinement by local search** on one objective, with no overlap and containment as
   hard constraints:

   cost = w₁·crossings + w₂·Σₑ f(lengthₑ / L) + w₃·bends + w₄·edges against the flow
   + w₅·area, with f(r) = (r − 1)² / r

   f penalises an edge that is much longer *or* much shorter than the target length L,
   symmetrically: f(1/r) = f(r), so half and double the target cost the same. Unlike a
   logarithm, it computes exactly with integers, so layouts are the same on every
   platform. Moves are
   single-node moves on the grid, swaps within a layer, and port-side flips, tried in ID
   order until none improves the cost or a budget is spent.

Edges are routed orthogonally between ports, around boxes (Wybrow, Marriott and Stuckey's
orthogonal connector routing), and crossings are counted on the routed paths. The weights
are tuned on fixtures, and the layout reports its metrics (crossings, the share of edges
outside [L/2, 2L], the ratio of longest to shortest, bends), so tests can hold it to
thresholds.

**Built, not adopted** (project owner, deviating from P4): layout and its features will
grow in ways no existing engine plans for. None would have served as it is anyway: ELK
needs a JavaScript or Java runtime beside the core and doesn't keep pinned positions in
nested layouts; Graphviz can't pin and nest at once, nor draw overlapping clusters; the
Python libraries handle neither nesting nor ports. ELK's layered output on the same
fixtures serves as a quality yardstick, in a development-only script that is never
shipped and nothing depends on.
Layout is this phase's largest risk.

**Fixtures:** the spec example; quakelog as soon as it is modelled; synthetic projects
from a seeded generator (sizes from 10 to 1000 elements, nesting up to four levels, with
fan-in, fan-out, cycles, and clusters of parents sharing children, including patterns
that can't be drawn); later, mtbf re-modelled in the current format.

### 3g. The UI server ([ADR 0007](../decisions/0007-browser-first-frontend.md)'s "one UI protocol")

*Decided* in [ADR 0023](../decisions/0023-ui-server.md) (accepted 2026-10-28): one
process runs the core and the layout and serves the web app over HTTP (project owner);
where the two differ, the ADR is current: JSON over HTTP with Server-Sent Events, not
JSON-RPC over a WebSocket, and aiohttp. *Done (2026-10-28):* `src/pernocta/server/`,
`pernocta serve`, scene differences in `views/diff.py`; api.md §9.

`pernocta serve [--port <n>] [--open]` serves the web app and the API to it, on
`localhost:8081` by default (project owner; 8080 until 2026-10-29).

- **Protocol:** JSON-RPC 2.0 over a WebSocket. Methods are the API's operations, one for
  one (P6), plus `scene`, `place`, `layout` and `subscribe`; notifications carry
  revisions (3c). Messages are the API's JSON, with `"api": 0`, and their schemas are
  generated from the result types, as MCP's output schemas will be.
- **Static files:** the web app's built bundle ships inside the Python package, so a user
  needs no Node.js. HTTP serves only those files.
- **Most of the work is on the server** (project owner): layout, routing, text
  measurement and everything the model says. On a revision the server sends a diff of
  the scene, not the whole scene.
- **For now the browser and the server are on one machine** (project owner); serving
  pernocta as a standard web app, to other machines, comes later, with TLS,
  authentication and concurrent users.
- **Security** (a local server is still a server):
  - It binds to 127.0.0.1 only.
  - It checks the `Origin` and `Host` headers and sends no CORS headers. Browsers let any
    web page open a WebSocket to `localhost`, so without this check a page the user visits
    could edit the model; the check also stops DNS rebinding.
  - A token in the URL, against other users of the same machine, waits for serving it as
    a standard web app.
- **The actor** for writes is the person running it (api.md §7).
- **Library:** chosen in the ADR, among the `websockets` package with a small static file
  server, Starlette with uvicorn, or aiohttp.

### Slice 3's exit

Scenes for every fixture, deterministic and within the layout thresholds. A scripted
session over the protocol can open a project, follow revisions while files change, move
elements and get them back where they were left. All of this is tested without a browser.

## Slice 4: the web app

### 4a. Stack (ADR)

The web app must run well on low-end hardware (project owner). Its cost is in the size
of what it draws and how it updates it, more than in the framework, so:
- **Scenes stay small:** a view shows one element's insides, one level deep (3e).
- **Pan and zoom is one transform** on the drawing, and changes nothing else.
- **Revisions arrive as diffs,** applied to the shapes they change.
- **A drag moves the shape at once,** and the server's answer (the stored position, any
  box pushed aside by rule 5) follows, so moving doesn't wait on the network.
- **The SVG stays light:** no filters or shadows.

*Decided* in [ADR 0024](../decisions/0024-web-app.md) (accepted 2026-10-29); where the two
differ, the ADR is current. *Done (2026-10-29):* `web/` (Svelte 5, Vite, Vitest,
Playwright), labels measured with IBM Plex Sans's widths, result schemas and generated
types, shared fixtures, requirements as HTML, the build hook; the app draws the root view
and follows changes. ADR 0024's "Added on implementation" lists what differs. In short:
- **Svelte 5, TypeScript strict, plain SVG; Vite, Vitest, Playwright** (Firefox and
  Chromium). The code is in `web/`; `web/src/core/` is plain TypeScript, tested without a
  browser, and holds the little logic the client has.
- **As little JavaScript and TypeScript as possible** (project owner): the core computes,
  the client draws, keeps view state and forwards input.
- **Baseline Widely Available** web features only, so other browsers and Electron work
  later without compatibility work.
- **The client may be on another machine** than the server: fonts are bundled, code opens
  through link templates (`vscode://` by default), and nothing waits on the network per
  frame.
- **IBM Plex Sans,** with its advance widths in the core, so labels are measured exactly.
- **Contracts are generated:** JSON Schemas for API results, TypeScript types from them,
  and shared fixtures for scene differences.
- **Requirements are rendered to HTML on the server;** icons are drawn as images.
- **The bundle isn't committed;** a Hatch build hook builds it into wheels.
- **Budgets** in CI on a throttled Chromium: 150 KB compressed, the first scene within a
  second, 30 frames a second panning 300 elements.

### 4b. What the first version does, in four steps

Each step ends with something the project owner can use; three of them end with a session
of testing by the owner (ADR 0024 §10).

- **4b.1 Viewer.** Open a project and its views, draw a scene, pan and zoom, enter (center)
  an element by click or hotkey and go back, reach the focused view; revisions redraw the
  scene through differences, without moving pinned elements. *Owner tests:* legibility,
  the look of regions, routes and badges, and speed on low-end hardware. *Done
  (2026-10-29),* waiting for the owner's test
  ([phase-3-viewer-test.md](phase-3-viewer-test.md)); ADR 0024 and ADR 0022 record
  what changed.
- **4b.2 Inspect.** Select a record to see what `get` gives: kinds, ports and connections,
  `templates`, requirements (rendered on the server, with their sections), code locations
  (opened through a link template), and the findings on it. A findings panel, filtered as
  `check` filters, linked to the diagram; drift drawn on the diagram: D1, D4, D8 and D9,
  and conformance.
- **4b.3 Arrange.** Move elements (`place`), with pushing and whole clusters; lay a view or
  a selection out again; expand, collapse and hide. *Owner tests:* how moving feels.
- **4b.4 Edit.** Add elements, in a view that centers or focuses on their parent, and edit
  them; add and edit ports, connections, invariants and requirements (the writes of api.md
  §4.8–§4.10); use a template. Each form shows what the change added and resolved. A write
  refused as stale (`StaleWrite`) reloads and asks again. Following changes made elsewhere
  is a client setting. *Owner tests:* modelling quakelog M0 and M1 with the GUI and the
  CLI, with a friction log.
- **Not in the first version:** batch writes, undo inside the app (git undoes), several
  users at once, serving to other machines, embedding in VS Code or Electron (after this
  phase, under P5), and LSP features.

### Slice 4's exit

The exit criteria below.

## Exit criteria

- **quakelog is modelled forward** (its plan's M0 and M1) with the GUI and the CLI
  together, with the friction log its plan asks for. That makes it slice 2's last step.
- **Views stay as arranged:** after any sequence of model edits, from the GUI, the CLI or
  files changed on disk, no pinned element has moved except by rule 4, and that is shown.
- **Layout quality:** on every fixture, no overlaps, and crossings and length outliers
  within the thresholds the layout ADR sets, measured against ELK's layered layout.
- **Live:** a change made outside the GUI is drawn within a second, on quakelog's size.
- **Deterministic:** the same scene on every run and every platform in CI.

## ADRs this phase needs

| ADR | Decides | Slice |
|---|---|---|
| Views and scenes | View records (revision 11), centering and focusing, Euler containment and its fallback, instance roots, rendering, badges | 3e |
| Layout | Clusters and the exact search, the objective, the algorithm, the stability rules, building rather than adopting (P4), thresholds | 3f |
| UI server and protocol | HTTP with Server-Sent Events, scene differences, security, the server library, how the bundle ships | 3c, 3g |
| Web app ([ADR 0024](../decisions/0024-web-app.md)) | Code layout, stack and compatibility, client and server apart, generated contracts, the font, shipping, budgets, testing by people | 4a |

## Decided (2026-10-27, project owner)

1. **Depth** depends on the view, most often one or two levels. Parents that share a child
   overlap even when the child isn't drawn.
2. **Several views per element,** each drawn centered or focused; the root view is of no
   element and only focused.
3. **Dotted external connections** end in a node a person can act on; its behaviour is
   decided in slice 4.
4. **A child with a parent outside the view** carries a badge naming it.
5. **Curated views are the base feature;** views of elements build on them, and graphics
   will be exported from them.
6. **Box sizes are the layout's,** from content; revised the same day: views store each
   box's rectangle, which the layout chooses ([ADR 0022](../decisions/0022-layout.md)).
7. **Moving a parent that shares children moves its whole cluster.**
8. **ELK** serves as a development-only yardstick for layouts.
9. **The server** runs on the same machine as the browser, on `localhost:8081` (8080 until the owner changed it, 2026-10-29); serving
   pernocta as a standard web app comes later.
10. **The web app uses Svelte 5.**
11. **The MCP server** comes after this phase.

## Decided (2026-10-29, project owner)

1. **The bundle is built, not committed;** a build hook puts it in wheels.
2. **IBM Plex Sans** is the font.
3. **Recent Firefox and Chromium** are tested; the app uses modern, mainstream features
   only, so that other browsers and Electron, later, need no compatibility work.
4. **The project owner** is the only tester for now.
5. **Code opens through `vscode://` links.** The browser may be on another machine than
   the server; the core and the UI server share one.
6. **Requirements' Markdown is rendered on the server;** the client has as little
   JavaScript and TypeScript as possible.
7. **Instance roots are drawn, unless their template marks them transient**
   ([ADR 0025](../decisions/0025-transient-instances.md)), as for consumer-producer pairs.
8. **The scene budget is 75 ms** for 50 boxes (ADR 0022 §8), from 50, for the refining
   search.

## Risks

| Risk | Mitigation |
|---|---|
| The layout is the largest piece of work, and quality is hard to judge | Fixtures and metrics from the start, including clusters that can't be drawn; a measured yardstick |
| Overlapping parents make layouts much harder | Clusters are solved first and separately, and kept small by modelling practice; the fallback always gives a drawing |
| Layout in Python is too slow for large views | Budgets in tests; layout one parent at a time, and only where something changed; profile before optimising |
| Cached sessions drift from fresh loads | The property test of 3b, run in CI |
| The web app grows logic of its own | ADR 0007's thin-client rule: everything but drawing and view state is in the core, and tested there |
| Slow machines | Small focused views, diffs, one transform for pan and zoom, budgets in CI |
| A local server is reachable by other software on the machine | Localhost only, `Origin`, `Host` and `Content-Type` checks (3g); a token with serving to other machines |
