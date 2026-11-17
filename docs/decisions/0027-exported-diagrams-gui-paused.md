# ADR 0027: Diagrams are exported to LikeC4 and Mermaid; the custom GUI is paused

**Status:** accepted (2026-11-10, project owner, who decided the direction on
2026-10-30: LikeC4 as the primary visualisation, Mermaid beside it, no pinned positions,
the custom GUI paused; its code deleted, git history being enough).
**Supersedes:** [ADR 0022](0022-layout.md) (layout), [ADR 0023](0023-ui-server.md) (the
UI server) and [ADR 0024](0024-web-app.md) (the web app), all paused; [ADR 0021](0021-views-and-scenes.md)
§2–§5 (containment, drawing modes, ports in scenes, positions) and its scenes. Its §1, the
view record, stays without `boxes` and `instances`.
**Amended:** 2026-11-16 by [ADR 0034](0034-vertical-slices-cli-first.md): the Mermaid exporter leaves the
near plan; the LikeC4 exporter stays as it is.
**Amends:** [ADR 0002](0002-structure-format.md) §1 ("no exporter" for LikeC4); FOUNDING
**P4**, whose list of adopted tools names LikeC4 again, as a diagram format (project owner,
2026-11-10);
[ADR 0007](0007-browser-first-frontend.md) (the local web app remains the intended GUI,
later). **Format:** record-format revision 14.

## Context

FOUNDING P4 says connect, don't rebuild. ADR 0022 deviated from it knowingly ("built, not
adopted") for three reasons: pinned positions that survive model changes, nesting, and
overlapping boxes for several parents. [ADR 0026](0026-tree-model-and-instance-records.md)
removes the third. The project owner has dropped the first as a goal: diagrams are
generated deterministically at the stages where a person reviews something (a proposal, a
pull request, a release), and keeping a hand-arranged picture stable is not a priority.
Nesting, the second, every layered engine does.

What phase 3 built so far: views and scenes (about 2,000 lines), layout (about 1,600),
the UI server (about 500), and a Svelte client (about 1,700 lines of TypeScript), with
the viewer step 4b.1 done and awaiting the owner's test. The plan called layout "this
phase's largest risk". Meanwhile the MCP server, which FOUNDING P6 calls the primary
interface, does not exist ([ADR 0028](0028-mcp-server-first.md)).

ADR 0002 dropped LikeC4 as the *source format* for sound reasons (flat string metadata,
positional identity, TypeScript tooling, files that are tool-written anyway) and, in
passing, ruled out an exporter. Those reasons do not apply to an export target. LikeC4's
viewer, VS Code extension and `likec4 start` server are mature, maintained, and draw
nested architecture diagrams well. Mermaid renders in GitHub, GitLab and most Markdown
viewers without any tool, which P13 values, and with containment a tree its subgraphs
fit again.

## Decision

### 1. LikeC4 is the primary visualisation

`pernocta export likec4 [--view <name>] [--out <dir>]` writes a LikeC4 workspace, derived
from the model. By default it goes to `pernocta/.cache/likec4/`, which is git-ignored; a
project that wants it committed passes `--out`. The person views it with the LikeC4 VS
Code extension or `likec4 start`.

The mapping:

| pernocta | LikeC4 |
|---|---|
| element | element, nested by `parent` |
| element kinds (the interval's `must`, else `may`'s single member, else `unit`) | element kind in `specification`, generated from the registry: `c4.component` becomes `c4_component`, with the pack's description and, where LikeC4 accepts it, its icon |
| port | none in LikeC4: a connection's two ports go into the relation's description and `metadata`, and a port with no connection is listed in its element's `metadata` |
| connection | relation, with pernocta's kinds as LikeC4 relationship kinds and the payload type as the label |
| requirement, `satisfies` | `links` to the requirement file and a `requirements` metadata entry |
| `lifecycle_status`, findings on a record | tags, with a style rule per tag |
| template instance | not drawn; `--instances` draws each instance's members as a group with the template's name |
| view (`of`, `depth`, `elements`, `expanded`, `hidden`) | a LikeC4 view with `include` and `exclude` rules; the root view is the default view |

The output is canonical: the same model gives the same text, byte for byte. The picture is
LikeC4's. The LikeC4 version the exporter targets is pinned and recorded; a test runs
`likec4 validate` over every fixture's export where Node.js is available, and is skipped
where it is not.

### 2. Mermaid is the second format

`pernocta export mermaid [--view <name>]` writes one flowchart per view, elements as nodes,
containment as subgraphs, connections as edges, with `classDef` styles for lifecycle,
findings and the diff states of [ADR 0029](0029-structural-diffs.md). Mermaid draws less
than LikeC4 (no ports, limited styling, one direction of flow), and the exporter does not
try to make up for it. Its job is the pull request comment and the README.

### 3. No pinned positions

`boxes` (stored rectangles, ADR 0022) and `instances` leave the view record. Layout belongs to the drawing tool.
Views remain curated records of what to draw (ADR 0021 §1), which both exporters read.

### 4. The custom GUI is paused

- **Deleted,** with no tag: git history keeps it, the last commit with the GUI being
  `5f0910e` ("Basic web app"). Deleted are `src/pernocta/layout/`, `views/geometry.py`, `views/scene.py`,
  `views/diff.py`, `src/pernocta/server/`, `web/`, the Hatch build hook, the font metrics,
  the scene schemas and the shared scene-difference fixtures.
- **Removed from the API and CLI:** `scene`, `place`, `layout`, `pernocta serve` and
  `view show` as a scene. `view add|edit|remove` and `get`/`list` of views stay.
- **Kept, because the MCP server needs them:** the session cache (phase 3 step 3b),
  revisions and watching (3c), and kinds and types in the API (3d). What a view draws
  (`drawn` in `pernocta.views`) stays as the exporters' input.
- **Dependencies dropped:** aiohttp and the web toolchain. `watchfiles` stays.

### 5. What resumes, and how

ADR 0007 is paused, not reversed: a local web app embedded by editors remains the intended
first-class GUI, after the agent-facing work has usage behind it
([ADR 0031](0031-measurement-before-features.md)). When it resumes:

- layout is **adopted** (ELK, Graphviz, or LikeC4's own), not built, unless the friction
  log shows a need no engine meets;
- the client draws scenes the core computes, as ADR 0007 says, if a Python-callable engine
  is chosen; otherwise the client lays out and ADR 0007's rule is amended then.

## Consequences

- **Record format, revision 14:** the view record loses `boxes` and `instances`.
- **ADR 0002 §1** is amended: diagrams come from exporters to LikeC4 and Mermaid, and from a
  GUI later.
- **ADR 0021, 0022, 0023, 0024, 0025** are marked superseded or paused at their heads,
  pointing here.
- **Phase 3** ([phase-3-gui.md](../phases/phase-3-gui.md)) is rewritten as paused, with a
  note of what was built and the commit it was last in; `docs/testing/4b.1-viewer.md` moves
  beside it as `phase-3-viewer-test.md`, as history.
- **cli.md and api.md:** `export likec4|mermaid` (an `export` operation with a format);
  §4.15 reduced to views; §9 (over HTTP) removed.
- **The LikeC4 exporter is the first fixture-driven exporter,** so its tests settle how
  exporters are tested: canonical output compared byte for byte, and validated by the
  target tool where available.
- **Risk:** LikeC4 has no ports, so a port-level picture waits for the GUI. The friction log
  records how often that is missed.

## Added on implementation (2026-11-10)

The GUI's code was deleted the day this ADR was accepted. Where that differs from the text
above:

- **No tag.** Git history is enough (project owner); the last commit with the GUI is
  `5f0910e`.
- **`views/structure.py` was deleted too.** It computed places, overlaps (C2) and clusters
  for the Euler drawing, not what a view draws; the exporters need only `drawn`, which
  stays in `pernocta.views`. So were `views/text.py` and `font.json`, the label metrics.
- **Also deleted:** `tools/bench_layout.py`, `tools/elk_yardstick.py` and `.mjs`,
  `tools/font_metrics.py`, `tools/scene_fixtures.py`, `tools/e2e_project.py`; the tests of
  layout, scenes, view structure and the server; the level-graph part of
  `tests/synthetic.py`; the `fonttools` development dependency.
- **`create` lost `at`,** and `element add` its `--at`: a new element is added to a view's
  `elements`, when the view wouldn't draw it anyway, and nothing is placed.
- **Record-format revision 14 followed the same day,** with ADR 0026's revision 13: the view
  record lost `boxes` and `instances`, and a file that still has them is refused at load,
  naming the revision. FOUNDING P4 names LikeC4 again (project owner).
- **Still to do:** the LikeC4 and Mermaid exporters themselves (§1, §2).
- 413 tests pass; pyright and ruff report nothing.

## Added on implementation: the LikeC4 exporter (2026-11-13)

`pernocta export likec4` (cli.md §5.11) and the API's `export` (api.md §4.17, which takes
the number ADR 0029 gave `diff`; `diff` and `apply` follow it). The code is
`src/pernocta/export/likec4.py`. Where it differs from §1, or settles what §1 left open:

- **LikeC4 1.60.0** (2026-10-15) is the version written for. A test checks the output with
  `likec4 validate` where LikeC4 is installed (`PERNOCTA_LIKEC4` names it), and is skipped
  elsewhere.
- **Files:** `likec4.config.json` and one `pernocta.c4`. The API returns them, and the CLI
  writes only those that changed.
- **Names LikeC4 reserves get a trailing `_`** (`views_`), which no snake_case name has.
  Element names and metadata keys share one list of 53 words: the keywords that can't be
  an identifier, tested one by one against 1.60.0, and its validator's `this`, `it`,
  `self`, `super`, `likec4lib` and `global`.
- **Kinds:** an element's LikeC4 kind is its kinds' `must`, the first by name when there
  are several, else `may`'s single member, else `unit`. Shapes aren't exported: the core
  knows no C4. A pack-declared style is for later, if the log asks. (Notation and icons:
  below.)
- **Relations:** a connection's kinds become one relationship kind, `data_trigger` for
  both, since LikeC4 gives a relation one kind. Its type is the title, cut at 60
  characters, with the whole type in `metadata`. LikeC4 refuses a relation within one
  element, or between an element and its ancestor, so such a connection is listed in the
  outer element's `metadata` (`inner_connections`).
- **Tags:** `lifecycle_status`, the worst severity among a record's findings (a port's
  count toward its element), and attributes whose value is `true`, such as `external`.
  (Style rules: below.)
- **`attrs.technology`** is LikeC4's `technology`; other attributes are `metadata`, with
  the ID, kinds, `language`, bindings, `satisfies`, templates and unconnected ports.
- **Views include exactly what they draw** (`drawn`), and their `of`, as one `include`
  list. LikeC4 lifts relations to the ancestors a view shows. The view named `root` is
  LikeC4's `index`; without one, LikeC4 makes its own.
- **Not done:** `--instances` (template instances as groups), and an MCP tool.

**`--serve` (2026-11-13, project owner):** `pernocta export likec4 --serve` starts
LikeC4's dev server on the export and exports again whenever the project changes, so no
one starts the server by hand (cli.md §5.11). The server is LikeC4's; pernocta only runs it
and keeps its input current, which P4 asks for. It writes nothing but the git-ignored
export, so it is not an integration in P5's sense. `Session.watch` now yields a change made
since the session's last load first: without it, a change between the export and the start
of watching was missed.

**What the picture says (2026-11-13, project owner):**

- **One visual channel per meaning.** Colour is for findings: yellow for info, orange for
  warnings, red for errors (LikeC4 has no yellow or orange, so the specification defines
  them); `external` is muted. A structural diff takes a dotted border with partial opacity
  (ADR 0029 §3), so a red finding and a red removal stay apart. A border alone never tells
  anything apart, being too faint to read, so `lifecycle_status` is a tag without a style.
- **Arrowheads say a connection's kinds**, through the kind hierarchy: filled for
  `trigger`, with or without `data`; hollow for `data` alone; open for `requires` alone;
  filled for anything else. Lines are solid; dotted is for diffs.
- **Two opposite connections of one type are one relation** (`<->`), with a head at each
  end from that end's own connection, and the kinds both have as its LikeC4 kind. Both
  connections, with their kinds and phase, are in `metadata`.
- **`custom.` is dropped** from the project's names where they are shown: kinds' notations
  and identifiers, and types in titles. Where two short identifiers would collide, the full
  ones are kept. `metadata` keeps names whole. A connection of type `nothing` has no title.
- **Findings** are in the `metadata` of the element or relation they concern, a port's on
  its element. Every view's description, in Markdown, goes on with the project's
  `check --stats` figures and every finding: those on elements and connections, then, in a
  section of their own, the others (packs, kinds, configuration).
- **Icons:** the icon of an element's LikeC4 kind (its own, or the one its ancestors agree
  on, if K1 found it usable) is copied to `icons/` beside `pernocta.c4` and named by the
  element. pernocta's own kinds have none yet.
