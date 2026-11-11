# ADR 0024: The web app

**Status:** accepted (2026-10-29, project owner), who also decided the shipping, the font,
the browsers, where client and server run, and server-rendered Markdown (below).
**Superseded** by [ADR 0027](0027-exported-diagrams-gui-paused.md) (2026-11-10): the web app in `web/` is deleted (last in commit `5f0910e`). Kept as history.
**Builds on:** [ADR 0007](0007-browser-first-frontend.md) (a thin client; the view model
apart from the framework), [ADR 0021](0021-views-and-scenes.md) (scenes),
[ADR 0022](0022-layout.md) (layout and label sizes in the core),
[ADR 0023](0023-ui-server.md) (the UI server). **Planned in:**
[phase 3](../phases/phase-3-gui.md), slice 4.

## Context

Slice 3 left a server that computes scenes, applies writes and streams scene differences.
Slice 4 is the web app that draws them and sends a person's actions back. Decided before
this ADR (2026-10-27): Svelte 5, plain SVG, no graph or diagram libraries, and good
performance on low-end hardware.

The project owner decided (2026-10-29):
- **As little JavaScript and TypeScript as possible.** What can be computed in the core
  is computed there; the client draws, keeps view state and forwards input.
- **Browsers:** recent Firefox and Chromium are tested. The app uses modern, mainstream
  web features, nothing cutting-edge, so that other browsers, and Electron later, work
  without compatibility work.
- **The client and the server may be on different machines.** The core and the UI server
  share one machine (ADR 0023); the browser need not. The client must not assume it shares
  a filesystem, fonts, or low latency with the server.
- **The font is IBM Plex Sans.**
- **The bundle is built, not committed,** and goes into the Python package when a wheel is
  built.
- **Requirements' Markdown is rendered on the server.**
- **Code opens through `vscode://` links** for now.
- **Testing by people:** the project owner, for now.

## Decision

### 1. Layout of the code

The source lives in `web/`, beside `src/`, not inside the Python package:

```
web/
  src/
    core/     plain TypeScript: no DOM, no Svelte
      api.ts         the operations (api.md §9), errors as values
      events.ts      the event stream, behind an interface
      scene.ts       scenes, and applying differences
      navigation.ts  history, entering and going back, modes, deep links
      drag.ts        moving shapes at once, then settling to the server's answer
      settings.ts    the client's settings (§5)
      types.ts       generated (§4), never edited
    render/   Svelte components drawing SVG: boxes, regions, outlines, ports, edges, badges;
              pan and zoom
    panels/   Svelte: the inspector, findings, forms
    App.svelte, main.ts
  tests/      Vitest for core/; Playwright end to end
```

- **The thin-client rule, enforced:** `core/` is tested without a browser, and a lint rule
  keeps it from importing `render/`, `panels/`, Svelte or DOM APIs. Components hold no
  logic beyond drawing and forwarding input.
- **What the client keeps:** pan and zoom, the selection, the history of views, which
  panels are open, its settings, and the scenes it was sent. Nothing else is state on the
  client.
- **Deep links** are hash routes, `#/view/V-…?mode=focused&select=E-…`, one for one with
  `pernocta://` URIs (ADR 0007), so they need no server-side routing.

### 2. Stack and compatibility

- **Svelte 5 and TypeScript in strict mode; Vite** builds; **Vitest** tests `core/`;
  **Playwright** tests the app against `pernocta serve` on the fixtures, in Firefox and
  Chromium; **svelte-check** and **ESLint** check it. The only runtime dependency is
  Svelte.
- **Baseline Widely Available** ([web-features](https://web.dev/baseline)) is the rule for
  JavaScript, CSS and HTML: features that every major browser has shipped for at least
  thirty months. It is a published, maintained line rather than one of our own, and Vite's
  build target and the lint configuration both name it.
- **For Electron later:** the API's base URL is a setting, not the page's origin; no
  service workers, no browser extensions' APIs, nothing that needs a particular page URL
  scheme.

### 3. Client and server apart

- **Fonts are bundled** (§6); nothing depends on the client's installed fonts.
- **Paths are the server's.** Code locations come as `file://` URIs on the server's machine
  (api.md §4.3); the client turns them into links through a template (§5), and never reads
  files itself.
- **Latency is assumed.** A drag moves the shape at once and sends one `place` when it ends;
  nothing sends a request per frame. Waiting for an answer shows as pending, not as a
  frozen page.
- **Security doesn't change here.** The server still binds to 127.0.0.1 (ADR 0023 §4);
  serving to other machines, with a token, TLS and authentication, is its own decision
  later. This ADR only keeps the client from depending on sharing a machine.

### 4. Contracts generated from the core

- **The core publishes JSON Schemas for its results** (scenes, scene differences, `get`,
  writes, revisions, errors), generated from the result types as the record schemas are,
  into `docs/spec/schemas/api/v0/`. MCP's output schemas will come from the same source.
- **The client's types are generated from those schemas** at build time
  (`json-schema-to-typescript`, a development dependency), so the client and the core can't
  disagree silently.
- **Shared fixtures for scene differences** (`tests/fixtures/scene-differences/`): pairs of
  scenes and their difference, written by the Python tests, which both `views/diff.py` and
  `web/src/core/scene.ts` must reproduce exactly.

### 5. Settings on the client

- **Code links:** a template, by default `vscode://file{path}:{line}:{column}`, filled from
  a location's URI and its `name_range`. Another editor, or VS Code's remote form
  (`vscode://vscode-remote/ssh-remote+<host>{path}…`) when the server is on another machine,
  is a different template.
- **Following changes** made elsewhere (ADR 0021 §6): on or off.
- Settings are kept in the browser's `localStorage`: they belong to the person and the
  machine they sit at, not to the project.

### 6. The font and label sizes

- **IBM Plex Sans** (SIL Open Font License) draws labels, in the weights the scene uses;
  **IBM Plex Mono** draws IDs. Both are bundled as WOFF2, with their licence.
- **The core measures labels with the font's own advance widths,** replacing the fixed table
  of ADR 0022 §3. `tools/font_metrics.py` reads the font with fontTools (a development
  dependency) and writes a table of widths into the core, which is committed; the core needs
  no font library at run time. Characters outside the table are measured as the widest one.
- **The client draws without kerning or ligatures** (`font-kerning: none`,
  `font-variant-ligatures: none`), so drawn widths equal measured ones, and a label never
  overflows the box the core sized for it.

### 7. Markdown, icons and other content from the project

- **Requirements are rendered on the server:** `read_resource` takes an optional
  `media_type`, `text/markdown` (the default, as now) or `text/html`, which renders the
  requirement with markdown-it-py with raw HTML disabled and links validated, so the client
  inserts the result without a Markdown library or a sanitizer of its own.
- **Icons** (SVG from packs) are drawn as images (`<image href="data:image/svg+xml,…">`), never
  inlined into the page's DOM, so a pack's SVG can't run script in the app.

### 8. Shipping

- **`web/dist` isn't committed.** A Hatch build hook runs the Vite build when a wheel or an
  sdist is built and puts the bundle at `pernocta/server/static/app/`; building a wheel needs
  Node.js, using one doesn't. The sdist includes `web/`'s sources.
- **From a checkout,** `pernocta serve` serves `web/dist` if it has been built, and the
  placeholder page otherwise.
- **In development,** Vite's dev server proxies `/api` to `pernocta serve`, rewriting `Host`
  and `Origin` to the server's own, so the server's checks stay as strict as they are
  (ADR 0023 §4).

### 9. Budgets

Checked in CI, in Chromium with its CPU throttled four times:
- **The bundle:** at most 150 KB of JavaScript and CSS, compressed, fonts aside.
- **The first scene:** drawn within one second of the page loading, on the spec example.
- **Panning** a view of 300 elements: at least 30 frames a second.

### 10. Steps, and testing by people

| Step | Does | Goal | The project owner tests |
|---|---|---|---|
| 4a | This ADR; the font table; result schemas and generated types; shared fixtures; `media_type`; the build hook; an empty app drawing one scene | The pipeline works end to end | |
| 4b.1 Viewer | Draw scenes; pan and zoom; enter and go back; centered and focused; live differences | A change outside the GUI is drawn within a second, nothing pinned moving | Legibility and look; speed on low-end hardware |
| 4b.2 Inspect | Selection; the inspector (`get`); requirements; code links; the findings panel; drift on the diagram | Everything `show` and `check` say is reachable | |
| 4b.3 Arrange | Drag (`place`), pushing, clusters; layout of a view or a selection; expand, collapse, hide | Views stay as arranged, and what the layout did is visible | How moving feels: dragging, pushing, cluster moves |
| 4b.4 Edit | Add and edit elements, ports, connections, invariants, requirements; templates; findings added and resolved; `StaleWrite`; following changes | Phase 3's exit | Modelling quakelog M0 and M1 with the GUI and the CLI, with a friction log |

Each session with the project owner comes with a short script of tasks and a place for
notes; between sessions, Playwright's screenshots are checked by whoever changes the
drawing.

## Consequences

- **Node.js** is needed to develop the web app and to build wheels, not to use pernocta.
- **New in the core:** the font table (layout sizes change once, when it replaces the
  fixed table, so stored views of the fixtures are laid out again), result schemas,
  `read_resource`'s `media_type`, and serving `web/dist` from a checkout.
- **New development tools:** Node packages under `web/`, and fontTools and the build hook
  on the Python side.
- **Not decided here:** how a dotted external connection's end node behaves, and how
  connections are drawn by hand (both in 4b, with the owner's testing); serving to other
  machines; embedding in VS Code or Electron.

## Added on implementation (4a, 2026-10-29)

- **The result schemas are declared, not derived.** Results build their JSON in `body()`
  methods, which can't be read as schemas, so `pernocta.api.schemas` declares each
  result's shape beside them, and `tests/test_api_schemas.py` checks real results against
  it (including scenes with regions and fallbacks); one file, `api.schema.json`, holds them
  all under `$defs`. They cover what 4b.1 needs; `get`, `check` and `list` follow in 4b.2.
  A result's `api` key is optional in them, since a result inside another
  (`EnterResult.write`) leaves it out.
- **Scenes say how they are drawn:** a `style` (grid, font, label size, header, padding,
  icon size), so the client hard-codes none of them; and boxes come in drawing order,
  outer first, which scene differences' `order` keeps.
- **Labels are 13 pixels,** which keeps box sizes close to the fixed table's; the owner's
  first test (4b.1) may change it. The table (`src/pernocta/views/font.json`) is written by
  `tools/font_metrics.py`.
- **The shared fixtures** are written by `tools/scene_fixtures.py` (five: adding, a cluster,
  removing, moving, a change of mode), and checked by pytest and Vitest.
- **TypeScript 6,** not 7: svelte-check and typescript-eslint don't support 7 yet.
- **No install scripts** (`web/.npmrc`): none of the packages needs one, and IBM's font
  packages would send telemetry from theirs.
- **`src/core/` is checked without the DOM** (`tsconfig.core.json`, `lib` without `DOM`),
  as well as by the lint rule; DOM adapters live in `src/browser/`.
- **Budgets:** the bundle's is checked by every build (16 KB of 150 at 4a). There is no CI
  yet; the first-scene and panning budgets come with the viewer (4b.1), as Playwright tests.
- **End to end:** `npm run e2e` builds the app and runs Playwright against `pernocta serve`
  on a fresh copy of the spec example (`web/scripts/e2e-server.mjs`), in Chromium and
  Firefox.
- `npm audit` reports one low-severity advisory in `deepmerge`, used by Svelte's Vite plugin
  at build time only, with no fix yet; it doesn't reach the bundle.

## Added on implementation (4b.1, 2026-10-29)

- **Scenes name their view and its element** (`name`, `of`) and the elements they mention
  without drawing them (`names`, their paths), so breadcrumbs, badges and end nodes need
  no further calls. A focused view's own element is no longer an "elsewhere" parent of
  every box in it.
- **Navigation is the browser's history:** each view and mode is a hash route, so Back,
  links and reloads work as they do anywhere; the selection replaces its entry instead of
  adding one.
- **The wheel zooms** about the pointer, and Ctrl+wheel is left to the browser (project
  owner, 2026-10-29); dragging pans. **Moving the view is always continuous:** held arrow
  keys pan and held `+` and `−` zoom at a steady rate, a tap glides briefly, and the zoom
  buttons and Fit animate. **The drawing can't be moved off screen:** at least 48 pixels
  of it stay in view. A view is fitted once, at 100% at most, when first drawn; later
  scenes of it keep the viewport.
- **Escape** closes the help, else clears the selection, else goes up a view.
- **The revision** is in the status's tooltip, not shown: it counts the versions of the
  project the server has seen since it started (api.md §4.13), which confused more than it
  told. The status keeps its state when a view opens a new stream, rather than flickering
  through "connecting".
- **The default port is 8081** (project owner, 2026-10-29).
- **Double-clicking an end node enters the element it stands for** (ADR 0021 §4 left its
  behaviour to slice 4); to be confirmed in the owner's test.
- **Drawn in layers:** box fills, regions, outlines, then borders, labels, icons and
  badges, then edges and ports, so overlapping parents show both borders. Badges are
  marks of at most two characters in fixed slots, with the full text as a tooltip
  (`core/badges.ts`); collapsed boxes are drawn as a stack.
- **Budgets,** as Playwright tests in Chromium with the CPU throttled four times: the
  first scene of the spec example in under 300 ms (budget 1 s); panning a 300-box view
  (an arrow key held) at 60 frames a second, the display's rate (budget 30), and zooming
  it at about 57, measured but not budgeted. The bundle is 24 KB compressed.
- **Drawing real views exposed layout problems,** fixed in the core: routes through their
  own boxes and along borders, and views of 300 elements taking minutes (ADR 0022,
  "Revised in slice 4").
- **The owner's test script** is [phase-3-viewer-test.md](../phases/phase-3-viewer-test.md).
