# ADR 0021: Views and scenes

**Status:** accepted (2026-10-27, project owner). Not yet implemented: record-format
revision 11 follows with the implementation (phase 3, 3e). Amended by
[ADR 0022](0022-layout.md): views store each box's rectangle, not only its
position (§1, §5).
Partly superseded by [ADR 0026](0026-tree-model-and-instance-records.md) and [ADR 0027](0027-exported-diagrams-gui-paused.md) (2026-11-10): §2–§5 (containment, drawing modes, ports in scenes, positions) and scenes. §1, the view record, stands without `boxes` and `instances`; exporters read it.
**Amends:** record-format §3.4 (`view`), as revision 11. **Builds on:**
[ADR 0007](0007-browser-first-frontend.md) (the core computes what is drawn),
[ADR 0013](0013-ports-parents-isolation.md) (parents expose their children's ports),
[ADR 0017](0017-templates.md) §7 (several parents; views may hide instance roots).
**Planned in:** [phase 3](../phases/phase-3-gui.md), 3e. Layout is the next ADR's subject.

## Context

People can't see a pernocta model today: the CLI shows one record at a time. Phase 3
builds a GUI on two rules from ADR 0007: the core computes everything that is drawn, and
a frontend only draws it. That needs two things this ADR defines:

- **What a view is:** which elements, ports and connections it draws, and how it keeps
  the arrangement a person gave it. A view is a record in the model (ADR 0002), so it is
  reviewed in git like any other.
- **What a scene is:** a view computed into positioned shapes, the one thing a frontend
  receives.

Several decisions were made by the project owner while planning phase 3 (2026-10-27):
curated views are the base; a view may be *of* an element, drawn **centered** or
**focused**; several parents are drawn as an **Euler diagram**; box sizes belong to the
layout; elements are rectangles with their icon in the upper right corner. This ADR turns
them into rules.

## Decision

### 1. A view lists what it draws; everything else builds on that

A view record holds:

| Field | Kind | Meaning |
|---|---|---|
| `id` | `V-` ID | |
| `name` | name | Unique among views (S3) |
| `of` | `E-` id | The element the view is of. Absent: the view is of no element |
| `primary` | bool | The view entering `of` opens (§3). Default false |
| `depth` | int ≥ 0 | How many levels below `of` are drawn; without `of`, below the top of the model. Default 0: only what `elements` lists |
| `elements` | set of `E-` ids | Elements drawn, besides those `depth` draws: the curated base |
| `expanded` | set of `E-` ids | Drawn elements whose children are drawn too, one level below the depth, for reading |
| `hidden` | set of `E-` ids | Elements not drawn, with everything below them, unless `elements` lists them |
| `instances` | set of `E-` ids | Instance roots drawn as outlines around their members (§2) |
| `positions` | set of `{ element, x, y }` | Where each drawn element is, in grid units, relative to its container (§5) |

So:
- **A curated view** lists `elements` and nothing else: a picture of exactly those
  elements, the base that exported graphics will come from.
- **A view of an element** has `of` and a `depth`, typically 1 or 2. Elements added below
  `of` later appear in it without being listed.
- **The root view** is the view named `root` (project owner): no `of`, and `depth = 1`,
  so it draws the model's top-level elements. It is created the first time it is opened.
- **An element may have several views,** and one of them is its **primary view**
  (project owner): the one entering it always opens (§3).

**What a view draws** is computed in this order:
1. Start from `elements`.
2. Add the descendants of `of` (or, without `of`, the top-level elements and their
   descendants) down to `depth` levels: depth 1 is the children.
3. Add the children of each `expanded` element that is drawn.
4. Remove each `hidden` element and its descendants, except those `elements` lists.
5. Remove instance roots (ADR 0017 §7), except those `elements` lists. An instance root
   in `instances` is drawn as an outline instead (§2).

`of` itself is not among the drawn elements: whether it appears depends on how the view is
drawn (§3).

### 2. Containment: rectangles, nested and overlapping

Every drawn element is a rectangle (a *box*). A drawn element's **drawn ancestors** are its
ancestors in the model that are drawn; its **nearest drawn ancestors** are those with no
drawn descendant that is also its ancestor.

A scene satisfies two rules:
- **C1. Inside its ancestors.** A drawn element's box lies inside the box of each of its
  nearest drawn ancestors, with a margin.
- **C2. Overlap means sharing.** Two drawn boxes, neither an ancestor of the other in the
  model, overlap exactly when the two elements share a descendant in the model, drawn or
  not. Otherwise they are disjoint.

Consequences:
- **Several parents give an Euler diagram.** An element with two drawn parents sits where
  their boxes overlap.
- **Parents overlap even when the child they share isn't drawn**, for example below the
  view's depth, so expanding them later finds the overlap already there and moves
  nothing.
- **Every element has a place, drawn or not.** The place of an element is its own box if
  it is drawn, and otherwise the intersection of its nearest drawn ancestors' boxes. That
  intersection is never empty. Nearest drawn ancestors are never ancestors of one
  another, and they all share the element, so by C2 their boxes pairwise overlap; and
  axis-parallel rectangles that pairwise intersect have a common intersection (Helly's
  property, which holds because it holds for intervals on each axis). It is a rectangle,
  since an intersection of rectangles is one. Ports of elements that aren't drawn are
  anchored on their place (§4).
- **Parents that pairwise share children have a common region,** by the same property,
  even when no element has all of them as parents. By C2, a box reaches into it only if
  it lies inside each of them or shares a descendant with each.
- These hold for overlaps of positive area too: the property holds for open intervals.

**When C1 and C2 can't both be met,** or the layout finds no way to meet them (the layout
ADR decides how hard it searches), the scene keeps as many elements in their Euler place
as it can. For each remaining element, it **falls back**:
- it is drawn inside one of its drawn parents, the first on its shortest path (ADR 0017
  §7);
- it carries a badge naming the others;
- each parent that misses it shows a link to it;
- the scene lists the fallback, and the reason, among its problems.

The fallback belongs to the view, not the model, so `check` doesn't report it.

**A drawn element with a parent the view doesn't draw** carries a badge naming that
parent, which leads to it (§7).

**An instance root in `instances`** is drawn as an outline around its members, not as a
box. If its members aren't next to each other, it is drawn as several outlines, one per
group, linked as one.

### 3. Centered and focused

How a view is drawn is the frontend's choice, not part of the record, so the two drawings
of a view share one arrangement:
- **Centered:** `of` is drawn as a frame filling most of the scene, with its ports on the
  frame, and everything the view draws inside it.
- **Focused:** `of` and its ports are not drawn. What the view draws fills the scene.
- **A view of no element can only be focused.**

**Entering** an element (a click or a hotkey in the GUI) always opens its primary view,
centered (project owner). If it has none, one is created, with `depth = 1` and
`primary = true`, even if the element has other views; those other views never change
what entering opens. A new view is laid out and its positions written when it is
created; laying it out again later is a separate operation (the layout ADR).

### 4. Ports and connections

- **A port is anchored on its owner's place:** on its box if the owner is drawn. If the
  owner isn't drawn, the port is anchored on the boundary of its place only when one of
  the drawn ancestors exposes it (ADR 0013, ADR 0017 §7): a connection leaves that
  ancestor through it. A port that nothing drawn exposes isn't drawn. In a centered
  view, the frame of `of` carries its own ports and the ports it exposes.
- **A connection is drawn between its two anchored ports.** If both its ports are
  anchored on the same place (a connection inside a collapsed element), it isn't drawn.
- **A connection with only one end in the view** is drawn from that end to an end node
  outside: in a centered view it runs solid to the frame's port and dotted beyond it; in
  a focused or curated view it is dotted from where it leaves what is drawn. The end node
  names what the connection leads to, and a person can act on it. What it does is decided
  with the web app (phase 3, slice 4).
- **A connection with neither end in the view** isn't drawn.
- **Connections are bundled where an element is collapsed** (project owner): connections
  in one direction between the same two places, where at least one of them is the place
  of an element the view doesn't draw (inside a collapsed element), are one edge, with
  their count and the connections it stands for. Connections between ports of drawn
  elements stay one edge each, since their ports are distinct points on the boxes. Other
  ways of bundling may be offered later, as options of a view.

### 5. Positions belong to the view, relative to the container

- **Grid units.** Positions are integers in grid units, the same unit the scene uses. How
  big a unit is on screen is the frontend's choice; the web app's first choice is 8 CSS
  pixels at 100%.
- **Relative to the container.** An element's container is:
  - for an element with one nearest drawn ancestor: that ancestor's box;
  - for an element with several: the region where the boxes of the innermost drawn
    elements containing all of them intersect, which is never empty (§2, by the same
    property), or the view itself if no drawn element contains them all;
  - for an element with none: the view.

  A position is the top-left corner of the element's box, relative to the top-left corner
  of its container's inside. So moving a box moves what is inside it without rewriting
  their positions.
- **Clusters move together.** Boxes that overlap because they share descendants form a
  cluster. Moving one moves the whole cluster and its contents (project owner). They share
  one container, so the move rewrites only their own positions.
- **Sizes are never stored.** The layout derives every box's size from its contents: a
  leaf from its label, icon and ports, a parent from its contents and the overlap regions
  it keeps for children it shares. Text is measured in the core with the metrics of the
  font the web app ships, so every renderer agrees. Sizes follow from stored positions
  and contents, so they are stable too.
- **Every new element is placed by the same mechanism,** whoever creates it (project
  owner): a person in the GUI, an agent, or the CLI. Creating an element places it in a
  view in the same write (§8): the view a person creates it in, or else its parent's
  primary view, if the parent has one. Where else it appears (a view whose `depth`
  reaches it), it has no position yet: the scene places it by the layout's incremental
  rule and marks it `provisional`, until someone moves it or lays the view out.

### 6. Views are always current; following changes is separate

- **A view shows the live model** (project owner). Every revision (api.md §4.13) that
  adds, changes or removes something a view draws gives that view a new scene, and a
  frontend showing it receives the new scene at once. Nothing anyone does, a person, an
  agent, or an edit on disk, can leave a shown view stale.
- **Following** is a separate routine, never part of adding an element (project owner):
  when elements are added outside the current view, `Session.follow(view, refs)` gives
  the smallest view that shows both the current view's element and the new ones: the
  primary view of their nearest common container (by the shortest-path rule of ADR 0017
  §7 when there are several), or `root` if none contains them all; and the elements to
  reveal and highlight in it. Revealing expands their ancestors in that scene only,
  without writing the view. If the current view already draws the new elements, it is
  the answer, and they are only highlighted. From a view of no element, other than
  `root`, the answer is `root`.
- **Whether to follow is the client's setting,** per person: switching views and
  highlighting what was added, or leaving agents working in the background while the
  current view keeps updating in place.

### 7. Scenes

A scene is a value the core computes from the model, one view, and how it is drawn. The
same inputs give the same scene, byte for byte (P7).

| Part | Holds |
|---|---|
| `view`, `mode`, `revision` | The view, `centered` or `focused`, and the session revision it was computed at |
| `boxes` | Per drawn element: a reference, its rectangle (scene coordinates) and stored position, label, kinds, icon (`pernocta://icon/{kind}`, drawn in the upper right corner), `frame` for the centered `of`, `collapsed` if it has children the view doesn't draw, `provisional` (§5), `revealed` (§6), and badges |
| `regions` | The overlaps of boxes, with the elements whose places they are, drawn or not |
| `outlines` | Instance roots in `instances`, as one or more rectangles each |
| `ports` | Per anchored port: a reference, the place it is on, side, position, direction, and `exposed` when it is anchored on an ancestor |
| `edges` | Per drawn connection, or bundle of connections (§4): references to the connections and their count, kinds, the route as points, where it turns dotted, and its end node, if it has one |
| `fallbacks` | Elements drawn by §2's fallback, with the links in parents that miss them |
| `problems` | Why each fallback was needed |
| `metrics` | The layout's measures of the scene (the layout ADR) |

**Badges** come from the rest of the model: findings on the element, by worst severity
and count; `lifecycle_status`; the templates it follows; the requirements it satisfies;
parents the view doesn't draw; and the fallback's other parents. Every part is keyed by a
record ID, so a frontend can apply a later scene as a difference (the UI server ADR).

### 8. Operations and checks

**API (version 0):**

| Operation | Does |
|---|---|
| `Session.scene(view, mode=None, reveal=())` | The scene. `mode` defaults to `centered` for a view of an element, `focused` otherwise; `reveal` expands the ancestors of these elements in this scene only (§6) |
| `Session.enter(ref, actor)` | The element's primary view (§3), created and laid out if it has none: a write only then |
| `Session.follow(view, refs)` | The view to switch to, and the elements to reveal and highlight, to show `refs` from `view` (§6). Reads only |
| `Session.place(view, moves, actor)` | Moves boxes: `moves` gives the new top-left corners in scene coordinates. The core converts them to relative positions, snaps them to the grid, moves clusters whole (§5), and writes the view |
| `create(…, view=V, at=(x, y))` | `create` (api.md §4.9) gains an optional view: an element created in a view is added to it (to `elements`, unless `depth` draws it anyway) and placed, in one write. Without `view`, an element is placed in its parent's primary view, if there is one (§5) |
| `Session.layout(view, scope=None)` | Lays out the view, or a selection, again (the layout ADR) |

Views are otherwise records like any other: `create`, `update` and `remove` (api.md §4.9).
The CLI gets `view add|edit|remove|show`, where `show` prints the scene as JSON.

**Findings** (record-format §6), for a view's own fields:
- **D7:** `of`, `elements`, `expanded`, `hidden`, `instances` or `positions` naming an
  element that doesn't exist.
- **S4** (warning), widened: a `positions`, `expanded` or `hidden` entry for an element the
  view doesn't draw (or wouldn't draw anyway); an `instances` entry that isn't an
  instance root.
- **S10** (warning): two primary views of one element, or a primary view of no element.
  Entering uses the one with the lowest ID.

## Consequences

- **Record format revision 11:** `of`, `primary`, `depth`, `expanded`, `hidden` and
  `instances` on views. `positions` change meaning, from absolute to relative to the container, in grid
  units, and from "some elements" to every drawn element once the view is laid out. The
  example project's `context` view is migrated, and its JSON Schema regenerated.
- **The scene is the frontend's only input** for drawing. A second renderer, a later SVG
  export of a curated view, or a Mermaid export of a view whose clusters are trees, reads
  scenes, never the model.
- **The layout ADR must meet C1 and C2,** place elements incrementally without moving
  pinned ones, decide how hard to search before falling back, and say which metrics a
  scene carries.
- **The UI server ADR** sends scenes and their differences, keyed by record ID, for every
  shown view on every revision that touches it (§6), and carries each client's choice to
  follow changes or not.
- **Not decided here:** what an end node does when someone acts on it, how the GUI reaches
  a focused drawing, and how requirements appear in views. Those are decided with the
  web app.

## Added on implementation (2026-10-28)

- **The `elsewhere` badge leaves out instance roots.** They are hidden on purpose (§1),
  and every image would carry them; the `templates` badge shows what an element follows.
- **A cluster counts as arranged** only when its stored boxes overlap where C2 requires;
  boxes stored before they could be arranged (by phase 3's stand-in layout) fall back,
  with the reason, until they are.

## Revised in slice 4, step 4b.1 (2026-10-29, project owner's review)

- **Instance roots are drawn like any element, unless transient** (§1, rule 5 removed;
  project owner's review; transient instances: [ADR 0025](0025-transient-instances.md)): hiding them left the spec example's root view without `usgs_exchange` and its
  `usgs_event_service`. A view still hides one through `hidden`, or draws it as an outline
  through `instances`; an outlined root doesn't use up a level of depth, its members that
  belong nowhere else taking its place. The `elsewhere` badge leaves out outlined roots
  only. Views now draw the instances of connection templates too, which in the spec
  example's `quakelog` makes a cluster of three (`cli_sync`, `sync_fetcher`,
  `sync_event_store`, all sharing `sync`).
- **Connections to what a view doesn't draw are solid,** with only a short dotted run
  (2 grid units) next to their end node, in centered and focused views alike (§4): the
  dots mark the end, not the whole way there. They leave the frame (or what is drawn)
  straight, and never bend outside it (ADR 0022, "Revised in slice 4").
- **The element a view is of is never an `elsewhere` parent** in it: in a focused view,
  every box would otherwise carry it.

## Decided (2026-10-27, project owner)

1. **Each element has one primary view,** which entering always opens; other views of it
   don't change that.
2. **New elements are placed by one mechanism,** for people and agents alike. Following
   them into another view is a separate routine and a client's choice; agents may work in
   the background. A shown view is never stale.
3. **The root view is the view named `root`.**
4. **Connections into collapsed elements are bundled,** with a count; other options may
   come later.
