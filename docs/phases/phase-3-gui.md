# Phase 3: The GUI

**Status:** planned (2026-10-27, project owner); not started. · **Depends on:** slices 1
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
  containment is a graph (an element may have several parents, ADR 0017 §7). Within a
  view, each element is drawn inside one *host* (below), which makes every view a tree;
  a Mermaid export of a view becomes possible again later, from the same scene.
- **The old slice 3** (core-architecture §6a) is spread out:
  - The in-memory cache of slice 3 is the first step towards the SQLite working store
    (ADR 0001), which follows when one process's cache is no longer enough.
  - The code index stays in memory and is cached per file. Persisting it waits with the
    working store; SCIP and the edges it gives (D2, D3) stay in phase 2.
  - The MCP server stays in phase 2. It needs the same long-lived session, caching and
    change notifications (MCP resource subscriptions), so it is cheapest right after
    slice 3, in parallel with slice 4 (open question 4).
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

## Slice 3: the core for a GUI

### 3a. Installing packs (done 2026-10-27)

`pernocta pack install <dir>` (api.md §4.12), so that a person can use the Python pack
without `--packs-dir`.

### 3b. Caching in a long-lived session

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

### 3c. Change notifications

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

### 3d. Kinds and types in the API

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

What a view shows, and how. A **scene** is a view computed into positioned shapes: the
core decides everything, and a frontend only draws it (ADR 0007).

**What a view record holds.** Today: `elements` and `positions` (record-format §3.4).
Proposed:

| Field | Meaning |
|---|---|
| `elements` | The elements drawn at the top of the view |
| `expanded` | Drawn elements whose children are drawn inside them. Children added to the model later appear in them too, placed without moving anything (3f) |
| `hidden` | Descendants of expanded elements that are not drawn |
| `hosts` | For an element drawn inside an expanded element and with several parents drawn: which parent draws it. By default, the first parent on its shortest path, the rule paths already use (ADR 0017 §7) |
| `positions` | `{ element, x, y }`, now relative to the host's content area, in grid units, so moving a parent moves its contents without rewriting them |

- **Several parents.** An element is drawn once, inside its host. Its other drawn parents
  show a reference to it (open question 1).
- **Instance roots** are hidden by default (ADR 0017 §7); their members carry a badge
  naming the template, and a view may show an instance as an outline.
- **Ports** sit on their element's boundary, inputs and outputs on opposite sides by
  default. A collapsed element shows the ports it exposes (ADR 0013, ADR 0017 §7), and
  connections from inside it end there.
- **Badges** from the rest of the model: findings by severity (drift, D9, conformance),
  `lifecycle_status`, requirements satisfied, kinds' icons.
- **A project's default view,** when it has none: its top-level elements, each expanded
  one level. It is computed, and written only when someone saves or changes it.
- **Box sizes** are derived: a leaf from its label, icon and ports; an expanded element
  from its contents. Text is measured with the metrics of the font the web app ships, so
  the core knows sizes exactly and every renderer agrees.

**API:** `Session.scene(view)` gives the scene: nodes (reference, rectangle, label,
kinds, icon, badges, host), ports (side, position, direction), edges (connection, kinds,
route as points, label), references for several parents, and the layout's metrics.
`Session.place(view, moves)` writes positions (snapped to the grid); `Session.layout(view,
scope)` lays out a selection, or the whole view, again on request. The CLI gets `view
add|edit|remove|show`, where `show` prints the scene as JSON.

### 3f. Layout (ADR)

Two requirements, from the project owner:
- **A view stays as the user arranged it.** Moving elements around must survive later
  changes to the model.
- **New views get a good default layout:** few connection crossings, and no connections
  that are much longer or much shorter than the others.

**Stability rules:**
1. **A position written in the view is never changed by layout.** Pinned elements stay
   where they are, whatever is added or removed around them.
2. **New elements are placed incrementally:** an element without a position is placed
   with the pinned ones fixed, near its connected neighbours or, if it has none, in the
   nearest free space in its host. Adding one element never moves another.
3. **Removing an element leaves its space empty.** Nothing reflows.
4. **When a box must grow** (a host gains a child), siblings it would overlap are pushed
   by the smallest translation that clears them, keeping their order. That is the one
   case where pinned elements move, and the scene says which moved.
5. **Re-layout happens only on request** (`layout`), for a selection or a whole view,
   and is an ordinary write that git shows and can undo.
6. **Positions are snapped to a grid,** so small nudges don't make noisy diffs, and are
   relative to the host (3e).
7. **Deterministic:** the same model and view give the same scene, byte for byte, on
   every machine. Ties are broken by ID; any randomness is seeded from the view's ID.

**The default layout** works bottom-up through the hosts: each expanded element's
contents are laid out first, which gives its size, then the level above. One level is
laid out in two stages:
1. **A layered start** (the Sugiyama framework): break cycles (Eades' heuristic), assign
   layers along the direction of flow, reduce crossings by barycenter sweeps with ports'
   order taken into account, and assign coordinates (Brandes and Köpf). Edges from and to
   the host's boundary ports are anchored on the host's sides. Unconnected groups are
   packed beside each other.
2. **Refinement by local search** on one objective, with no overlap and containment as
   hard constraints:

   cost = w₁·crossings + w₂·Σₑ (ln(lengthₑ / L))² + w₃·bends + w₄·edges against the flow
   + w₅·area

   The squared log ratio penalises an edge that is much longer *or* much shorter than the
   target length L, symmetrically: half and double the target cost the same. Moves are
   single-node moves on the grid, swaps within a layer, and port-side flips, tried in ID
   order until none improves the cost or a budget is spent.

Edges are routed orthogonally between ports, around boxes (Wybrow, Marriott and Stuckey's
orthogonal connector routing), and crossings are counted on the routed paths. The weights
are tuned on fixtures, and the layout reports its metrics (crossings, the share of edges
outside [L/2, 2L], the ratio of longest to shortest, bends), so tests can hold it to
thresholds.

**Build or adopt (P4).** Existing engines were considered:
- **ELK** (elkjs or Java) has layered, compound and port-aware layouts, but needs a
  JavaScript or Java runtime next to the core, and doesn't keep pinned positions in
  compound graphs or use this objective.
- **Graphviz** `dot` lays out clusters but can't pin positions; `neato` can pin, but has
  no clusters.
- **Python libraries** (networkx, grandalf) don't handle compound graphs or ports.

The plan is to implement the published algorithms above in the core, where determinism,
pinning and the objective are ours, and to use ELK's layered output on the same fixtures
as the quality bar, in a development-only script. This deviates from P4 for a stated
reason, so it is decided in the layout ADR, which can still choose ELK if the comparison
favours it. Layout is this phase's largest risk.

**Fixtures:** the spec example; quakelog as soon as it is modelled; synthetic projects
from a seeded generator (sizes from 10 to 1000 elements, nesting up to four levels, with
fan-in, fan-out, cycles and several parents); later, mtbf re-modelled in the current
format.

### 3g. The UI server ([ADR 0007](../decisions/0007-browser-first-frontend.md)'s "one UI protocol")

`pernocta serve [--port <n>] [--open]` serves the web app and the API to it.

- **Protocol:** JSON-RPC 2.0 over a WebSocket. Methods are the API's operations, one for
  one (P6), plus `scene`, `place`, `layout` and `subscribe`; notifications carry
  revisions (3c). Messages are the API's JSON, with `"api": 0`, and their schemas are
  generated from the result types, as MCP's output schemas will be.
- **Static files:** the web app's built bundle ships inside the Python package, so a user
  needs no Node.js. HTTP serves only those files.
- **Security** (a local server is still a server):
  - It binds to 127.0.0.1 only.
  - It requires a random token, given in the URL `--open` opens.
  - It checks the `Origin` and `Host` headers, against other sites and DNS rebinding, and
    sends no CORS headers.
- **The actor** for writes is the person running it (api.md §7).
- **Library:** chosen in the ADR, among the `websockets` package with a small static file
  server, Starlette with uvicorn, or aiohttp.

### Slice 3's exit

Scenes for every fixture, deterministic and within the layout thresholds. A scripted
session over the protocol can open a project, follow revisions while files change, move
elements and get them back where they were left. All of this is tested without a browser.

## Slice 4: the web app

### 4a. Stack (ADR)

- **TypeScript in strict mode, built with Vite.** Vitest tests the view model; Playwright
  tests the app end to end against `pernocta serve` on the fixtures.
- **Rendering is plain SVG,** drawn from the scene, with pan and zoom (`d3-zoom`).
  Layout and routing come from the core, so a diagramming framework would mostly get in
  the way: xyflow wants to own positions, and GLSP brings a server model of its own. Both
  were ADR 0007's items to evaluate.
- **A UI framework for the panels and forms,** kept apart from the view model, which is
  plain TypeScript (ADR 0007): React, or Svelte (open question 5).
- **The font** is bundled, and its metrics are the ones the core measures with (3e).

### 4b. What the first version does

- **Open a project and its views,** draw a scene, pan and zoom, expand and collapse, and
  switch hosts and hidden elements.
- **Select a record** to see what `get` gives: kinds, ports and connections, `templates`,
  requirements (rendered Markdown, with their sections), code locations (opened in the
  editor through a `file://` or editor URL), and the findings on it.
- **A findings panel,** filtered as `check` filters, linked to the diagram. Drift is drawn
  on the diagram: D1, D4, D8 and D9, and conformance.
- **Edit:** move elements (`place`); add and edit elements, ports, connections, invariants
  and requirements (the writes of api.md §4.8–§4.10); use a template. Each form shows
  what the change added and resolved.
- **Live:** revisions redraw the scene without moving pinned elements. A write refused
  as stale (`StaleWrite`) reloads and asks again.
- **Not in the first version:** batch writes, undo inside the app (git undoes), several
  users at once, embedding in VS Code (after this phase, under P5), and LSP features.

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
| Views and scenes | View records (revision 11), hosts, references for several parents, instance roots, collapse, badges, the default view | 3e |
| Layout | The objective, the algorithm, the stability rules, building rather than adopting ELK (P4), thresholds | 3f |
| UI server and protocol | JSON-RPC over WebSocket, revisions, security, the server library, how the bundle ships | 3c, 3g |
| Web app stack | Framework, renderer, testing | 4a |

## Open questions

1. **Elements with several parents:** shown in their other parents as a small reference
   box that leads to the element (recommended), or as a badge on the element only?
2. **When layout positions are written:** when a view is created, so that it is fully
   pinned from the start (recommended); or only when someone moves something, leaving the
   rest computed?
3. **New children of an expanded element:** shown automatically, placed incrementally
   (recommended); or only once added to the view?
4. **The MCP server:** right after slice 3, in parallel with slice 4 (recommended), or
   after this phase?
5. **The web app's UI framework:** React (the largest ecosystem, and well supported in
   VS Code webviews), Svelte (less code), or no framework for the panels at all?

## Risks

| Risk | Mitigation |
|---|---|
| The layout is the largest piece of work, and quality is hard to judge | Fixtures and metrics from the start; ELK as the measured bar; the ADR may still choose ELK |
| Layout in Python is too slow for large views | Budgets in tests; layout one host at a time, and only where something changed; profile before optimising |
| Cached sessions drift from fresh loads | The property test of 3b, run in CI |
| The web app grows logic of its own | ADR 0007's thin-client rule: everything but drawing and view state is in the core, and tested there |
| A local server is reachable by other software on the machine | Localhost only, a token, `Origin` and `Host` checks (3g) |
