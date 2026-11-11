# ADR 0022: Layout

**Status:** accepted (2026-10-27, project owner). Implemented 2026-10-28
(`src/pernocta/layout/`, `src/pernocta/views/geometry.py`); see "Added on implementation".
**Superseded** by [ADR 0027](0027-exported-diagrams-gui-paused.md) (2026-11-10): layout belongs to the drawing tool, and `src/pernocta/layout/` is deleted (last in commit `5f0910e`). Kept as history.
**Amends:** [ADR 0021](0021-views-and-scenes.md) §1 and §5: a view stores each drawn
element's rectangle, not only its position (project owner). **Builds on:** ADR 0021 (C1
and C2, places, clusters, containers), [ADR 0007](0007-browser-first-frontend.md)
(layout is computed in the core, deterministically). **Planned in:**
[phase 3](../phases/phase-3-gui.md), 3f.

## Context

A scene (ADR 0021 §7) needs every box's rectangle, every port's position and every edge's
route. Two requirements come from the project owner:
- **A view stays as the person arranged it.** Minimal repositioning means minimal
  surprises: later changes to the model must not rearrange what was placed.
- **A new view gets a good layout:** few connection crossings, and no connections much
  longer or much shorter than the others.

ADR 0021 adds hard rules: a box lies inside each of its nearest drawn ancestors (C1); two
boxes, neither an ancestor of the other, overlap exactly when their elements share a
descendant (C2); clusters of overlapping boxes move together; and when C1 and C2 can't be
met, or aren't met within the search, the scene falls back for the fewest elements it can.
Layout must be deterministic, byte for byte on every platform (P7), fast enough for slow
machines (phase 3), and built rather than adopted (project owner, deviating from P4:
layouts will gain features no existing engine plans for).

ADR 0021 kept only positions, with sizes derived from content. That leaves the overlap of
parents that share an element the view doesn't draw without anything to hold it, and
makes every box's size move with its contents. So the project owner decided that views
store rectangles.

## Decision

### 1. A view stores rectangles

`positions` (ADR 0021 §1) becomes **`boxes`**: a set of `{ element, x, y, width, height }`,
integers in grid units. `x` and `y` are relative to the element's container (ADR 0021 §5);
`width` and `height` are the box's own.

- **The layout chooses sizes,** from content (ADR 0021's decision 6 stands in that
  respect): a person moves boxes, but doesn't resize them, for now.
- **A stored box is what is drawn,** unless its content needs more room: then the drawn
  box is grown to the size its content needs (§3), and pushes what it grows into (§6).
- **A box never shrinks by itself.** If its content needs less room than it has, it keeps
  its size until someone lays the view out again (§6). A box that shrank on its own would
  be a surprise too.
- **Overlaps are stored,** since the boxes are: parents that share an element the view
  doesn't draw keep their overlap in the record, and expanding them later finds it there
  (ADR 0021 §2).
- **Grid units are 8 pixels** at 100% (project owner), and positions snap to every unit.

### 2. What each routine does, and what it writes

| Routine | When | Writes |
|---|---|---|
| **Measure** | every scene | nothing: the room each box's content needs, and port positions |
| **Place incrementally** | every scene, for drawn elements without a stored box | nothing: they are marked `provisional` (ADR 0021 §5) |
| **Grow and push** | every scene, where content needs more room than a box has | nothing; a write that grows a box writes what it grew and pushed |
| **Lay out** | when a view is created, and when someone asks (`Session.layout`, for a view or a selection) | the boxes it laid out |
| **Move** | `Session.place` | the boxes that moved, and those they pushed |
| **Route** | every scene | nothing: edges are never stored |

Reading a scene never writes a file. Creating a view, laying one out, moving boxes, and
creating an element in a view (ADR 0021 §8) write boxes.

### 3. Geometry

- **Integers in grid units** for every position and size, so a scene's numbers are exact,
  and the same on every machine.
- **A box** has a header (its label on the left, its kind's icon in the upper right corner),
  a padding, and room on its sides for its ports. The room a leaf needs follows from its
  label's width (measured with the web app's font metrics, which the core ships), its icon
  and its ports, rounded up to the grid, with a minimum. A parent needs room for its
  header, its padding, and its contents where they are stored.
- **Ports** are always derived (project owner): their side and their order along it are
  chosen on every scene to reduce crossings, never stored. In a directed level (§5),
  inputs go on the left and outputs on the right.
- **Boxes stay inside their containers,** at non-negative positions: a box can't be moved
  past its container's top or left edge, and moving it right or down grows the container
  (§6).

### 4. Clusters first

A **cluster** is a set of boxes that overlap because they share descendants (ADR 0021 §5).
When a level is laid out, each cluster's **arrangement** is decided first: how its boxes
overlap.

- **As orders of edges.** Two axis-parallel rectangles overlap exactly when their
  intervals overlap on both axes, and one lies inside another exactly when its intervals
  lie inside the other's on both. So an arrangement is an order of the boxes' left and
  right edges along x, and of their top and bottom edges along y. It must give:
  - an overlap, with room, for every group of boxes sharing a descendant, drawn or not;
  - disjoint boxes for every pair sharing nothing (C2);
  - room in each box outside the others for its own contents, so that a box with contents
    of its own never lies inside another.
- **The search.** Below a size limit (initially clusters of 4 boxes, set by measurement),
  orders are enumerated exhaustively, with pruning, so the answer is definite: a scene can
  say an arrangement is impossible. Above the limit, the search is bounded by a budget, and
  a scene can say only that none was found. Deciding this exactly is hard in general, of
  the same family as recognising graphs of boxicity 2, but clusters are small in practice:
  several parents are meant to be rare (ADR 0021 §2).
- **The fallback** (ADR 0021 §2) demotes as few elements as it can: it tries demoting one
  element at a time, in ID order, then pairs, within the budget, and keeps the first set
  that makes an arrangement possible.
- **Coordinates** follow from the chosen orders: each order, together with the room each
  region's contents need, gives difference constraints (this edge at least so far before
  that one). The smallest coordinates that meet them are longest paths in a graph of
  constraints, which is exact, fast and deterministic.
- **An existing cluster** whose stored boxes no longer meet C1 or C2 after a model change
  (a new shared child, say) is grown and pushed into shape in the scene, as for any box
  (§6), keeping the stored arrangement where it still holds; if that can't meet the rules,
  the scene falls back for the elements concerned until the cluster is laid out again.

Laid out, a cluster is a block, and the level above treats it as one box.

### 5. Laying out a level

A view is laid out bottom-up: each expanded element's contents first, which gives its size,
then the level above. One level (the children of one container, with clusters as blocks)
is laid out in two stages.

**Directed or not** (project owner). Many models have cycles, and a direction of flow
doesn't always make sense. A level is **directed** when breaking its cycles needs few
reversed edges: the fewest a greedy heuristic finds (Eades, Lin and Smyth, in ID order),
at most a tenth of its edges, initially, tuned on fixtures. A directed level is laid out
left to right; any other level is laid out without a direction.

**A start:**
- **Directed** (the Sugiyama framework): reverse the edges found above; assign layers
  along the flow (longest path, then balanced); reduce crossings by barycentre sweeps,
  alternately left to right and right to left, with ports' order taken into account, ties
  broken by ID; assign coordinates with Brandes and Köpf's method, for boxes of different
  sizes; compact.
- **Undirected:** the same stages, with layers by breadth-first distance from the box with
  the most connections (ties by ID) instead of along a flow, so that connected boxes start
  near one another.

Edges to and from the container's own boundary ports are anchored on its sides; boxes with
no connections at this level are placed after the connected ones, in ID order.

**Refinement by local search**, on one cost, with C1, C2 and no overlap as hard rules:

    cost = w₁·crossings + w₂·Σₑ f(lengthₑ / L) + w₃·bends + w₄·edges against the flow + w₅·area

- **Lengths.** f(r) = (r − 1)² / r penalises an edge for being longer or shorter than the
  target length L, symmetrically: f(1/r) = f(r), so half and double the target cost the
  same, and very long or very short edges cost the most. It equals
  (length − L)² / (length · L), computed exactly with integers, unlike a logarithm, whose
  last bit can differ between platforms. L is a constant in grid units, tuned on fixtures,
  so that views look alike.
- **Against the flow** counts only in a directed level: edges running right to left.
- **Crossings** count pairs of routed edges that cross (§7). An edge never passes through a
  box it doesn't start or end in: the router goes around.
- **Moves:** one box to a nearby grid point; two boxes of one layer swapped; a port moved to
  the other side or along its side. They are tried in ID order, and a move is kept if it
  lowers the cost, until none does or the budget, proportional to the level's size, is
  spent.
- The weights w₁ … w₅ are integers, tuned on the fixtures (§10).

### 6. Stability

ADR 0021 §5's rules, made precise:
1. **Layout never changes a stored box,** except by growing and pushing (rules 4 and 5).
2. **Incremental placement.** A drawn element without a stored box is placed with every
   stored box fixed, given the size its content needs. Its candidates are grid points in
   its container near the barycentre of the elements it is connected to, or, if it has
   none, near the container's existing content. A candidate may overlap other boxes: they
   are pushed (rule 4). The element goes where the cost, plus a penalty for each grid unit
   it pushes another box, is lowest, ties broken by row and then column. Elements without
   stored boxes are placed in ID order, each seeing those placed before it.
3. **Nothing reflows on removal.** A removed element's space stays empty, and its container
   keeps its size.
4. **Pushing** (project owner: new and dragged elements push others out of the way). A box
   that lands on, or grows into, a box it must not overlap (C2) moves that box by the
   smallest translation that clears it, to the right or downward, keeping the order of what
   it passes; what that moves is pushed the same way in turn, and containers grow to hold
   what is pushed. A scene says what it pushed.
5. **Growing.** A box whose content needs more room than its stored size is drawn larger,
   to the right and downward, and pushes. Growth in a scene is derived: until a write
   touches the view, the stored boxes stay, and if the content shrinks again, the box and
   what it pushed return to their stored places. A write that grows a box, such as creating
   an element in a view, writes the grown box and what it pushed.
6. **Moving.** `place` takes the new top-left corners in scene coordinates. Each is
   snapped, made relative to its container, and kept non-negative (§3). Moving a box in a
   cluster moves the whole cluster, and what is inside it, by the same translation (project
   owner). A moved box pushes what it lands on (rule 4), and everything that moved is
   written.
7. **Laying out on request** (`layout`) lays out a selection, or the whole view, as if new,
   with everything outside the selection fixed; boxes may shrink to what their content
   needs. It writes the boxes it laid out. It is an ordinary write: git shows it, and can
   undo it.

### 7. Routing

- **Orthogonal routes** between ports, around boxes (Wybrow, Marriott and Stuckey's
  orthogonal connector routing): a graph of the horizontal and vertical lines that pass
  boxes' corners and ports, a shortest-path search on it costing length and bends, and a
  last pass that spreads apart segments that would run on top of each other. An edge
  leaves a port at right angles to its side.
- **Routes are computed on every scene** and never stored: they follow from the boxes,
  which are stable.
- **Dotted ends** (ADR 0021 §4) leave their port at right angles, beyond the frame in a
  centered view or the drawn content in a focused one, to an end node placed so end nodes
  don't overlap one another.
- **Bundles** (ADR 0021 §4) are routed as one edge.

### 8. Determinism and speed

- **Integers only** in every decision, as above. Wherever an order isn't otherwise
  decided, record IDs decide it. The same model, view and mode give the same scene, byte
  for byte, and a test compares scenes computed from inputs given in shuffled orders.
- **Budgets,** in tests, on the fixtures: measuring, growing and routing a scene of 50
  boxes within 75 ms (50 until 2026-10-29, when the project owner raised it for the
  refining search, "Revised in slice 4"); incremental placement of one element within 20 ms; laying out a
  view of 50 boxes within 500 ms; all in pure Python, on CI's machines. Layout works one
  container at a time, so a change re-lays only the containers it touches.

### 9. Metrics

Every scene carries its layout's measures, for tests and for a frontend that wants to show
them:

| Metric | Means |
|---|---|
| `crossings` | Pairs of edges that cross |
| `bends` | Corners in routes, in all |
| `target_length`, `length_ratio`, `length_outliers` | L; the longest route over the shortest; the share of routes outside [L/2, 2L] |
| `directed`, `against_flow` | Per level, whether it was laid out as directed; edges running right to left in directed levels |
| `area` | The scene's bounding box |
| `violations` | Breaches of C1, C2 or overlap: 0 unless something is wrong |
| `provisional`, `grown`, `pushed`, `fallbacks` | How many boxes are placed provisionally, were grown or pushed in this scene, or fell back |

### 10. How layouts are judged

- **Fixtures:** the spec example; quakelog, once modelled; synthetic projects from the
  seeded generator (`tests/synthetic.py`), from 10 to 1000 elements, nested up to four
  levels, with fan-in, fan-out, cycles, directed and undirected levels, and clusters of
  parents sharing children, including clusters that can't be arranged.
- **Properties,** tested on all of them: no violations; the same scene for shuffled
  inputs; adding elements moves stored boxes only by pushing; removing one moves nothing;
  moving a box in a cluster moves the cluster; a scene computed again after a write that
  grew a box is the scene before it.
- **A yardstick:** ELK's layered layout, run on the same fixtures by a development-only
  script that is never shipped and nothing depends on (project owner). The thresholds the
  tests hold pernocta's layouts to (crossings and length outliers against ELK's) are set
  from the first measurements and recorded with the tests.

## Consequences

- **ADR 0021 is amended:** §1's `positions` are `boxes`, and §5's "sizes are never stored"
  becomes "sizes are the layout's, stored with the positions". Its other rules stand.
- **Record format revision 11** (with ADR 0021): `boxes` on views, `{ element, x, y, width,
  height }`; the example's `context` view is migrated; S4 covers `boxes` entries for
  elements the view doesn't draw.
- **New code:** `src/pernocta/layout/`, pure Python, used by `Session.scene`, `enter`,
  `place`, `layout`, and `create` with a view (ADR 0021 §8).
- **A font is chosen** with the web app's stack (phase 3, 4a): the core ships its metrics,
  the web app the font. Until then, tests measure with a fixed table.
- **Not decided here:** resizing by hand, what an end node does, animation between scenes,
  and level of detail when zoomed out; they come with the web app, or later.

## Added on implementation (2026-10-28)

Where the first implementation differs from the decision above, or leaves part of it for
later, and what it measured.

- **Coordinates** use the priority method (each box aligned to its neighbours' median, in
  a few passes, keeping order and gaps), not yet Brandes and Köpf's method; layers are not
  yet balanced after longest-path layering. Crossing reduction adds the transpose
  heuristic (swapping neighbours within a layer while that removes crossings) to the
  barycentre sweeps.
- **The local search** estimates edges as straight lines from side to side, and moves one
  box at a time; swaps within a layer and port flips are not yet among its moves.
  Measured: without the search, the random graphs below have 159 crossings; with it, 94.
  A larger budget doesn't help: the search settles in a local minimum.
- **Clusters** are searched exhaustively up to 3 boxes, and within a budget (20 000 pairs
  of axis orders) up to 4, where an exhaustive search can take over a second; larger
  clusters aren't searched. An arrangement also gives each box a top-left cell of its
  own, so a label is never covered. The fallback demotes all of a cluster's shared
  elements, not yet the fewest.
- **Routing** tries simple shapes first (straight, a Z, a U or S around boxes) and, of the
  free ones, takes the one crossing the fewest edges already routed, then the shortest;
  only if every shape is blocked does it search the grid of lines through obstacles'
  edges. Routes can't follow the layering's dummy nodes, since routes are recomputed from
  stored boxes on every scene.
- **Removing an element** lets go of it in views (§6, rule 3): its boxes and list entries
  go, and the views of it go with it, as its ports do. Views no longer hold an element.
- **Measured** (`tools/bench_layout.py`, `tools/elk_yardstick.py`):
  - **Speed:** laying out a view of 50 boxes takes 422 ms, and computing its scene 31 ms,
    within the budgets of §8. Placing one box among 50 takes 25 ms when they are spread
    out, and up to 270 ms when every spot pushes. One level of 50 boxes with 60 random
    edges is laid out in 443 ms.
  - **Against ELK's layered layout,** on ten random graphs of 20 boxes: 94 crossings
    against ELK's 29, and 112 length outliers against ELK's 202. These are the first
    thresholds, held by `tests/test_layout.py`. Closing the gap on crossings is the main
    follow-up: Brandes and Köpf, swap moves, and routes through the gaps between layers.

### Revised in slice 4, step 4b.1 (2026-10-29)

Drawing real views in the web app showed problems the metrics didn't:
- **Routes went through their own boxes.** Each route's two end boxes weren't obstacles,
  so a backward edge could cut across its own box, and the yardstick's harness did the
  same: 81 route segments on its graphs ran through a box, which the crossing count never
  saw. Now every box is an obstacle but the ends' ancestors (the containers a route runs
  inside); routes leave and enter across the side their port is on.
- **Routes ran along borders,** hiding them: nudging moved a segment one unit onto a box's
  edge, and straight shapes ran along edges as if they were free. Nudging now never moves a
  segment into a box or onto any border, and a shape running along a border (of a box, a
  container or the frame) is priced as a crossing. A dearer price removed few more of them
  and cost many crossings.
- **A request and its response keep a direction** (§5): an edge the heuristic reverses
  doesn't count against a level's direction when its opposite is an edge too. The spec
  example's root view, with a request-response pair, was laid out as undirected.
- **Ports are ordered by where their connections lead** (§7, "derived"): on each side,
  by the mean height of the boxes they connect to, so that two connections leaving one box
  don't cross on the way out (the spec example's `sync`); ties and ports leading nowhere
  drawn go by ID.
- **Containers have room inside, left and right** (3 grid units, from 1), so that a child
  whose connections cross its container's border isn't pressed against it.
- **Ports face their connections, on any of four sides** (project owner's review: "the
  left-to-right-ness is valued far too highly"). This replaces §3's "inputs go on the
  left and outputs on the right". An end faces where its connection leads: below or above
  when the two boxes share some width, else left or right; it faces left when it comes
  from outside the view and right when it goes there; and it follows its direction when
  one box is inside the other. A port takes the side most of its connections face. On top
  and bottom, ends sit in the middle of the width the two boxes share, so the connection
  runs straight; on left and right, they are ordered by where they lead. Two connections
  between the same boxes are ordered by edge on both, so they run parallel. Routes run
  between any two sides: two vertical sides are the horizontal case transposed, and mixed
  sides take an L or a Z.
- **Routes stay inside the box they belong to:** the innermost box containing both ends is
  walled in, and the label bands of the boxes a route runs inside are obstacles.
  Containers have room above and below their children (2 grid units) as well as at the
  sides, for routes to pass around them inside.
- **Routes to the outside never bend outside** (project owner's review): a route runs
  inside the frame (or, in a focused view, around everything drawn) to a point on its
  side, the left for what comes in and the right for what goes out, and then straight to
  its end node, placed level with that point. Of up to eight heights to leave at, the one
  whose route costs least is chosen; the port's own height first.
- **Routes don't touch** (project owner's review: "drawn connection lines should never
  touch at a corner or overlap"): running along another route, or having a corner or an
  end on one, is priced at three crossings, when choosing a shape and in the grid search;
  and nudging moves a segment off any route it touches, not only off one on its own line.
  Routes from or to the same port are exempt: they share a trunk and branch, as a tree.
- **Ports are spread along their side** (project owner's review), evenly over the rows
  (or, on top and bottom, near the columns they aim at) that no other box covers, so that
  in a cluster no line has to cross a box to reach a port.
- **Clusters leave the room containers keep:** the arrangement sizes each box's own cell
  with the same room inside (3 at the sides, 2 above and below) as children are placed
  with; with the old padding, children spilled out of their own cell into overlaps.
- **A search refines the routes** (project owner's review: "the more of these improvements
  you make findable by the search the better"). After routing, it tries changes one at a
  time and keeps a change only if the total cost falls: each route's length, bends and
  borders run along, and each pair's crossings and touches. The rules it tries, for the
  ends of routes that cross, touch, run along a border or bend twice or more: swapping two
  neighbouring ends on a side; moving an end to the nearest free places along its side;
  moving it to another side its connections could face (toward a peer along either axis
  it is apart on, so a route can turn the corner once, as an L). A change is tried with
  simple shapes only, never the grid search. It is deterministic: a fixed order, and a
  budget of 24 changes per scene.
- **Ends aim to line up:** an end whose box shares port rows (or columns) with its peer's
  sits in the middle of what they share, so the connection can run straight; the others
  are spread evenly along the side.
- **Only a container's label is an obstacle,** not its whole label band, so a route can
  leave a container through its top.
- **Laying out straightens:** after a level is laid out, a box beside one it connects to
  moves up or down by up to 4 grid units, if that is free, so that their port rows overlap
  and the connection can run straight; the box with fewer connections moves, once at most.
- **Speed:** a scene of 50 boxes takes about 70 ms; the search costs about 20 ms of it, and
  cutting its budget cuts what it finds. The project owner raised §8's budget from 50 ms
  to 75 ms for it (2026-10-29).
- **Known:** a connection between boxes in different containers of a cluster (an instance's
  own part and an overlap) can't be straightened by laying out, which works within one
  level; and connections between the regions of overlapping collapsed boxes (in the root
  view of the spec example, `fetcher` in both `quakelog` and `usgs_exchange`, talking to
  `usgs_event_service` in `usgs_exchange` alone) aren't drawn yet.
- **A hub goes ahead of what only it talks to** (§5): when the cycle-breaking heuristic
  must choose between nodes with as many edges in as out, it takes the one with more edges
  in all, so a service answering a hub's requests goes after it, level with it.
- **Routes around boxes try the heights just past each box in their way,** nearest
  first, before the grid search, rather than only past everything; with walls and label
  bands among the obstacles, the old heights were always blocked.
- **Speed:** the grid search runs on plain integers, with the unavoidable bends in its
  estimate; crossings and touches are counted in one pass over the segments drawn so far,
  with a quick rejection by bounds. A scene of 50 boxes takes 47 ms (budget 50).
- **Re-measured** on the same graphs: 95 crossings, 89 length outliers, no segment
  through a box, 20 along a border and 48 touches (from 94, 112, 81, 85 and, before
  touches were priced, 116). The thresholds in `tests/test_layout.py` are now 100
  crossings, 95 outliers, none through a box, 22 along borders and 50 touches;
  `tests/test_scenes.py` requires no touches and no port on another box in every view of
  the spec example. The gap to ELK (29 crossings) is wider than first measured, and remains
  the main follow-up; the border runs that remain come from the grid search, which doesn't
  price them yet.
- **Speed,** on views of 300 boxes, which took minutes:
  - The transpose step counts only the crossings between the two nodes it would swap,
    which gives the same decisions (checked: identical layouts) far faster.
  - The grid search finds obstacles near each step through a coarse index, uses A* with
    the Manhattan distance as its estimate, gives up at once when an end lies inside a box,
    and after 20 000 states, falling back to a simple route.
  - Placing a box near neighbours far above or left of its container no longer fails: the
    target is clamped into the container.
  - Measured: entering the root view of a 300-element project 50 s → 4.5 s; its scene with
    every element drawn (depth 3) 79 s → 6 s, laid out 83 s → 9 s; 50 boxes laid out in
    229 ms, their scene in 37 ms (`tools/bench_layout.py`).
- **Known:** a scene that draws many new boxes at once (raising a view's depth without
  laying it out) places them one at a time, and on the 300-element project leaves 486
  containment violations; expanding should lay out what it expands (4b.3).

## Decided (2026-10-27, project owner)

1. **Views store rectangles,** not only positions.
2. **Direction of flow** doesn't always make sense: a level is laid out left to right
   only when it is directed.
3. **New and dragged elements push others** out of the way.
4. **Ports' side and order are always derived,** for now.
5. **Grid units are 8 pixels** at 100%.
