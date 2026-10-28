"""Geometry for scenes (ADR 0022): sizes, rectangles in scene coordinates, port points and
routes, from a view's stored boxes and the layout (`pernocta.layout`).

- **Stored boxes** are drawn as stored, grown when their content needs more room; a grown
  box pushes its siblings (ADR 0022 §6, rule 5).
- **Boxes without a stored rectangle** are placed one at a time among the fixed ones, and
  push what they land on (rules 2 and 4). In a scene that is read, they are `provisional`
  and the pushes are derived; a write that places them stores them and what they pushed.
- **Laying out** (`fresh`: when a view is created, or on request) lays out each container
  whose boxes are all fresh as a new level (§5), and arranges its clusters (§4).
- **Clusters** whose stored boxes overlap as C2 requires are drawn as stored; others fall
  back (ADR 0021 §2) until the view is laid out.
- **Routes** are orthogonal (§7).
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from pernocta.layout import clusters as arranging
from pernocta.layout import level as levels
from pernocta.layout import place as placing
from pernocta.layout.route import nudged, route
from pernocta.layout.shapes import Point, Rect, around
from pernocta.model.model import Model
from pernocta.model.records import Box
from pernocta.views.structure import End, Structure

# Grid units (8 pixels at 100%, ADR 0022 §1).
HEADER = 3  # the label's band, the icon in its upper right corner
PADDING = 1
PORT_GAP = 2
MIN_WIDTH = 10
MIN_HEIGHT = 5
ICON = 2
GAP = 2
STUB = 6  # how far a dotted end reaches beyond what is drawn
LABEL_UNITS_PER_8_CHARS = 7  # a fixed table until the font is chosen (ADR 0022)

__all__ = ["Geometry", "Point", "Rect", "arrange", "label_width"]


def label_width(label: str) -> int:
    """A label's width in grid units, by the fixed table (ADR 0022 §3)."""
    return -(-len(label) * LABEL_UNITS_PER_8_CHARS // 8)


@dataclass
class Geometry:
    rects: dict[str, Rect] = field(default_factory=dict[str, Rect])  # box → in the scene
    relative: dict[str, Rect] = field(default_factory=dict[str, Rect])  # box → in its container
    provisional: set[str] = field(default_factory=set[str])
    grown: set[str] = field(default_factory=set[str])
    pushed: set[str] = field(default_factory=set[str])
    fallbacks: dict[str, str] = field(default_factory=dict[str, str])  # element → parent drawn in
    unarranged: list[frozenset[str]] = field(default_factory=list[frozenset[str]])  # clusters
    directed: dict[str, bool] = field(default_factory=dict[str, bool])  # container → directed?
    problems: list[str] = field(default_factory=list[str])
    ports: dict[str, tuple[Point, str]] = field(default_factory=dict[str, tuple[Point, str]])
    # Per edge: its points, and the range of them (first, last) drawn dotted, if any.
    routes: list[tuple[list[Point], tuple[int, int] | None]] = field(
        default_factory=list[tuple[list[Point], tuple[int, int] | None]]
    )
    end_nodes: list[Point | None] = field(default_factory=list[Point | None])
    origins: dict[frozenset[str], Point] = field(default_factory=dict[frozenset[str], Point])


def arrange(
    model: Model,
    structure: Structure,
    label: Callable[[str], str] | None = None,
    fresh: frozenset[str] = frozenset(),
    forced: Mapping[str, Point] | None = None,
) -> Geometry:
    """The geometry of a scene. `fresh` elements are laid out as new; `forced` ones are put
    at these positions, relative to their containers, and push what they land on."""
    return _Arranger(
        model, structure, label or (lambda e: model.elements[e].name), fresh, forced or {}
    ).run()


class _Arranger:
    def __init__(
        self,
        model: Model,
        structure: Structure,
        label: Callable[[str], str],
        fresh: frozenset[str],
        forced: Mapping[str, Point],
    ) -> None:
        self.model = model
        self.s = structure
        self.label = label
        self.fresh = fresh
        self.forced = forced
        self.g = Geometry()
        self.stored: Mapping[str, Box] = {
            b.element: b for b in structure.view.boxes if b.element not in fresh
        }
        self.layout_parent: dict[str, frozenset[str]] = dict(structure.containers)
        self.euler: set[frozenset[str]] = set()
        self.to_arrange: list[tuple[frozenset[str], list[frozenset[str]]]] = []

    def run(self) -> Geometry:
        self._clusters()
        children: dict[frozenset[str], list[str]] = {}
        for box in sorted(self.s.boxes):
            children.setdefault(self.layout_parent[box], []).append(box)
        self.children = children
        self._contents(frozenset())
        for key in sorted(k for k in children if len(k) > 1):
            self._contents(key)
        self._place(frozenset(), Point(0, 0))
        self._ports()
        self._edges()
        return self.g

    # ---- clusters (ADR 0021 §2, §5; ADR 0022 §4)

    def _shared(self, cluster: frozenset[str]) -> list[str]:
        return [
            b
            for b in sorted(self.s.drawn)
            if len(self.s.parents.get(b, frozenset())) > 1 and self.s.parents[b] <= cluster
        ]

    def _groups(self, cluster: frozenset[str]) -> list[frozenset[str]]:
        """The sets of members that share descendants, drawn or not."""
        model = self.model
        found: set[frozenset[str]] = set()
        below = {m: set(model.descendants(m)) for m in cluster}
        for element in sorted(set[str]().union(*below.values())):
            holders = frozenset(m for m in cluster if element in below[m])
            if len(holders) > 1:
                found.add(holders)
        return sorted(found, key=sorted)

    def _clusters(self) -> None:
        for cluster in self.s.clusters:
            members = set(cluster)
            shared = self._shared(cluster)
            everything = members | set(shared)
            if all(m in self.stored for m in everything) and self._overlapping(cluster):
                self.euler.add(cluster)
                continue
            if everything <= self.fresh:
                self.to_arrange.append((cluster, self._groups(cluster)))
                continue
            self._fall_back(
                cluster,
                "they share descendants, so they should overlap: laying the view out again "
                "arranges them",
            )

    def _fall_back(self, cluster: frozenset[str], why: str) -> None:
        self.g.unarranged.append(cluster)
        for element in self._shared(cluster):
            first = self._first_parent(self.s.parents[element])
            self.g.fallbacks[element] = first
            self.layout_parent[element] = frozenset({first})
        self.g.problems.append(f"{', '.join(sorted(cluster))}: {why}")

    def _overlapping(self, cluster: frozenset[str]) -> bool:
        """Whether a cluster's stored boxes overlap where C2 requires: its members share a
        container (ADR 0021 §5), so their stored rectangles compare directly."""

        def rect(key: str) -> Rect:
            box = self.stored[key]
            return Rect(box.x, box.y, box.width, box.height)

        return all(
            rect(a).overlaps(rect(b))
            for pair in self.s.overlaps
            if pair <= cluster
            for a, b in [sorted(pair)]
        )

    def _first_parent(self, parents: frozenset[str]) -> str:
        """The first parent on an element's shortest path (ADR 0017 §7)."""
        model = self.model

        def depth(e: str) -> tuple[int, str]:
            path = model.path(e) if e in model.elements else None
            return (len(path.split(".")) if path else 0, e)

        return min(parents, key=depth)

    # ---- sizes and positions within containers, innermost first

    def _leaf_size(self, box: str) -> tuple[int, int]:
        ports = [self.model.ports[p] for p in self.model.ports_of(box)]
        inputs = sum(1 for p in ports if p.direction == "consumes")
        outputs = len(ports) - inputs
        width = PADDING + label_width(self.label(box)) + 1 + ICON + PADDING
        height = HEADER + max(inputs, outputs, 1) * PORT_GAP + PADDING
        return max(width, MIN_WIDTH), max(height, MIN_HEIGHT)

    def _needed(self, box: str) -> tuple[int, int]:
        leaf = self._leaf_size(box)
        inside = self.children.get(frozenset({box}), [])
        if not inside:
            return leaf
        right = max(self.g.relative[c].right for c in inside)
        bottom = max(self.g.relative[c].bottom for c in inside)
        return (
            max(leaf[0], PADDING + right + PADDING),
            max(leaf[1], HEADER + bottom + PADDING),
        )

    def _contents(self, container: frozenset[str]) -> None:
        """Rectangles of a container's boxes, relative to its inside."""
        boxes = list(self.children.get(container, []))
        for box in boxes:
            self._contents(frozenset({box}))
        sizes = {b: self._needed(b) for b in boxes}
        frame = self.s.frame
        stored: dict[str, Rect] = {}
        new: list[str] = []
        for box in boxes:
            if box == frame:
                # The frame isn't a drawn element: it sits at the view's origin, so its
                # contents' positions mean the same centered or focused (ADR 0021 §3, §5).
                stored[box] = Rect(0, 0, *sizes[box])
            elif box in self.forced:
                at = self.forced[box]
                width, height = sizes[box]
                if box in self.stored:  # moving a box never shrinks it
                    width = max(width, self.stored[box].width)
                    height = max(height, self.stored[box].height)
                stored[box] = Rect(at.x, at.y, width, height)
            elif box in self.stored:
                b = self.stored[box]
                need = sizes[box]
                width, height = max(b.width, need[0]), max(b.height, need[1])
                if (width, height) != (b.width, b.height):
                    self.g.grown.add(box)
                stored[box] = Rect(b.x, b.y, width, height)
            else:
                new.append(box)
        self._grow_shared(stored)
        blocks = self._cluster_blocks(boxes, sizes)
        rects = dict(stored)
        if new and not stored and set(new) <= self.fresh:
            rects.update(self._level(new, sizes, blocks))
        elif new:
            rects = self._incremental(new, sizes, rects, blocks)
        # Boxes that grew, or were put somewhere, push what they land on (ADR 0022 §6).
        movers = sorted(b for b in rects if b in self.g.grown or b in self.forced)
        if movers:
            pushed = placing.push(
                rects, movers, may_overlap=self._may_overlap, together=self._together
            )
            self.g.pushed |= set(pushed.moved)
            rects = pushed.rects
        for box, rect in rects.items():
            self.g.relative[box] = rect

    def _grow_shared(self, rects: dict[str, Rect]) -> None:
        """A parent in an Euler cluster grows to hold the shared elements stored beside it."""
        for box, rect in list(rects.items()):
            shared = [
                rects[b]
                for b in rects
                if box in self.s.parents.get(b, frozenset()) and b not in self.g.fallbacks
            ]
            if not shared:
                continue
            right = max(rect.right, *(r.right + PADDING for r in shared))
            bottom = max(rect.bottom, *(r.bottom + PADDING for r in shared))
            if (right, bottom) != (rect.right, rect.bottom):
                rects[box] = Rect(rect.x, rect.y, right - rect.x, bottom - rect.y)
                self.g.grown.add(box)

    def _cluster_blocks(
        self, boxes: list[str], sizes: Mapping[str, tuple[int, int]]
    ) -> dict[str, dict[str, Rect]]:
        """Clusters of this container being arranged, laid out as blocks: the lowest
        member's ID → each box's rectangle in the block (members and what they share)."""
        here = set(boxes)
        blocks: dict[str, dict[str, Rect]] = {}
        for cluster, groups in self.to_arrange:
            if not cluster <= here:
                continue
            shared = self._shared(cluster)
            own = {
                m: _block([self.g.relative[c] for c in self.children.get(frozenset({m}), [])])
                for m in cluster
            }
            by_group: dict[frozenset[str], list[str]] = {}
            for element in shared:
                by_group.setdefault(self.s.parents[element], []).append(element)
            group_sizes = {
                g: _row([sizes[e] for e in by_group.get(g, []) if e in sizes]) for g in groups
            }
            found = arranging.arrange(sorted(cluster), groups, own, group_sizes)
            if found.arrangement is None:
                why = (
                    "they can't be arranged so that each overlaps exactly where it shares"
                    if found.complete
                    else "no arrangement was found within the search's budget"
                )
                self._fall_back(cluster, why)
                continue
            arranged = found.arrangement
            inside: dict[str, Rect] = dict(arranged.rects)
            for group, start in arranged.shared.items():
                x = start.x
                for element in by_group.get(group, []):
                    width, height = sizes.get(element, (MIN_WIDTH, MIN_HEIGHT))
                    inside[element] = Rect(x, start.y, width, height)
                    x += width + GAP
            # Members' own contents start inside their header (clusters.Arrangement.own).
            self.euler.add(cluster)
            blocks[min(cluster)] = inside
        return blocks

    def _level(
        self,
        new: list[str],
        sizes: Mapping[str, tuple[int, int]],
        blocks: Mapping[str, dict[str, Rect]],
    ) -> dict[str, Rect]:
        """A container laid out as new (ADR 0022 §5), clusters as blocks."""
        in_block = {b: rep for rep, inside in blocks.items() for b in inside}
        node_sizes: dict[str, tuple[int, int]] = {}
        for box in new:
            if box in in_block:
                if box == in_block[box]:
                    block = around(list(blocks[box].values()))
                    node_sizes[box] = (block.right, block.bottom)
                continue
            node_sizes[box] = sizes[box]
        edges, leaving = self._level_edges(set(new), in_block)
        laid = levels.lay_out(node_sizes, edges, leaving)
        for node in node_sizes:
            self.g.directed[node] = laid.directed
        rects: dict[str, Rect] = {}
        for node, at in laid.positions.items():
            if node in blocks:
                for box, inner in blocks[node].items():
                    rects[box] = inner.moved(at.x, at.y)
            else:
                rects[node] = Rect(at.x, at.y, *node_sizes[node])
        return rects

    def _incremental(
        self,
        new: list[str],
        sizes: Mapping[str, tuple[int, int]],
        fixed: dict[str, Rect],
        blocks: Mapping[str, dict[str, Rect]],
    ) -> dict[str, Rect]:
        """Boxes without a stored rectangle, one at a time, in ID order (ADR 0022 §6)."""
        rects = dict(fixed)
        in_block = {b: rep for rep, inside in blocks.items() for b in inside}
        edges, _ = self._level_edges(set(new) | set(fixed), in_block)
        for box in new:
            if box in in_block and box != in_block[box]:
                continue
            inside = blocks.get(box)
            if inside is not None:
                block = around(list(inside.values()))
                size = (block.right, block.bottom)
            else:
                size = sizes[box]
            neighbours = [
                rects[other].centre
                for u, v in edges
                for other in ((v,) if u == box else (u,) if v == box else ())
                if other in rects
            ]
            at, pushed = placing.place(
                rects,
                size,
                neighbours,
                may_overlap=lambda other: False,
                together=self._together,
            )
            rects = pushed.rects
            self.g.pushed |= set(pushed.moved)
            placed = (
                {m: r.moved(at.x, at.y) for m, r in inside.items()}
                if inside is not None
                else {box: Rect(at.x, at.y, *size)}
            )
            rects.update(placed)
            for key in placed:
                if key not in self.fresh and key not in self.forced:
                    self.g.provisional.add(key)
        return rects

    def _level_edges(
        self, nodes: set[str], in_block: Mapping[str, str]
    ) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        """Edges between this container's boxes, and edges leaving it, as node keys."""
        model = self.model

        def node_of(end: End) -> str | None:
            if end.place is None:
                return None
            for element in sorted(end.place):
                for candidate in (element, *model.ancestors(element)):
                    if candidate in nodes:
                        return in_block.get(candidate, candidate)
            return None

        inner: list[tuple[str, str]] = []
        leaving: list[tuple[str, str]] = []
        for edge in self.s.edges:
            a, b = node_of(edge.source), node_of(edge.target)
            if a is not None and b is not None and a != b:
                inner.append((a, b))
            elif a is not None and b is None:
                leaving.append((a, "out"))
            elif b is not None and a is None:
                leaving.append((b, "in"))
        return inner, leaving

    def _may_overlap(self, a: str, b: str) -> bool:
        return any({a, b} <= cluster for cluster in self.euler) or (
            frozenset({a, b}) in self.s.overlaps
        )

    def _together(self, key: str) -> list[str]:
        """A box, and the rest of its arranged cluster with what they share."""
        parents = self.s.parents.get(key, frozenset())
        for cluster in sorted(self.euler, key=sorted):
            if key in cluster or (len(parents) > 1 and parents <= cluster):
                return sorted({*cluster, *self._shared(cluster)})
        return [key]

    # ---- positions, top-down

    def _place(self, container: frozenset[str], origin: Point) -> None:
        self.g.origins[container] = origin
        for box in self.children.get(container, ()):
            rect = self.g.relative[box].moved(origin.x, origin.y)
            self.g.rects[box] = rect
            self._place(frozenset({box}), Point(rect.x + PADDING, rect.y + HEADER))
        for key in sorted(k for k in self.children if len(k) > 1 and k not in self.g.origins):
            rects = [self.g.rects[e] for e in sorted(key) if e in self.g.rects]
            region = rects[0] if rects else None
            for other in rects[1:]:
                region = region.intersection(other) if region else None
            if region is not None:
                self._place(key, Point(region.x + PADDING, region.y + PADDING))

    # ---- ports and routes

    def _ports(self) -> None:
        for box, ports in sorted(self.s.ports.items()):
            rect = self.g.rects.get(box)
            if rect is None:
                continue
            inputs = [p for p in ports if self.model.ports[p].direction == "consumes"]
            outputs = [p for p in ports if p not in inputs]
            for side, listed, x in (("left", inputs, rect.x), ("right", outputs, rect.right)):
                for i, port in enumerate(sorted(listed)):
                    self.g.ports[port] = (Point(x, rect.y + HEADER + i * PORT_GAP + 1), side)

    def _place_rect(self, place: frozenset[str]) -> Rect | None:
        rects = [self.g.rects[p] for p in sorted(place) if p in self.g.rects]
        if not rects:
            return None
        region: Rect | None = rects[0]
        for other in rects[1:]:
            region = region.intersection(other) if region else None
        return region or rects[0]

    def _point(self, end: End, outgoing: bool, index: int) -> tuple[Point, str] | None:
        if end.place is None:
            return None
        if end.port is not None and end.port in self.g.ports:
            return self.g.ports[end.port]
        rect = self._place_rect(end.place)
        if rect is None:
            return None
        side = "right" if outgoing else "left"
        x = rect.right if outgoing else rect.x
        return Point(x, rect.y + HEADER + (index % max(1, rect.height - HEADER))), side

    def _obstacles(self, *ends: End) -> list[Rect]:
        """Every box but the ends' own and their ancestors: a route may run inside a
        parent it starts in, never through another box."""
        model = self.model
        clear: set[str] = set()
        for end in ends:
            for element in end.place or ():
                clear |= {element, *model.ancestors(element)}
            if end.port is not None and end.port in model.ports:
                owner = model.ports[end.port].element
                clear |= {owner, *model.ancestors(owner)}
        return [r for b, r in sorted(self.g.rects.items()) if b not in clear]

    def _edges(self) -> None:
        drawn = list(self.g.rects.values())
        right = max((r.right for r in drawn), default=0)
        left = min((r.x for r in drawn), default=0)
        frame = self.g.rects.get(self.s.frame) if self.s.frame else None
        routes: list[list[Point]] = []
        dotted: list[tuple[int, int] | None] = []
        nodes: list[Point | None] = []
        used: set[Point] = set()
        for index, edge in enumerate(self.s.edges):
            start = self._point(edge.source, True, index)
            end = self._point(edge.target, False, index)
            obstacles = self._obstacles(edge.source, edge.target)
            if start is not None and end is not None:
                routes.append(route(start[0], start[1], end[0], end[1], obstacles, routes))
                dotted.append(None)
                nodes.append(None)
                continue
            anchored = start if start is not None else end
            assert anchored is not None
            outward = start is not None
            node = Point(right + STUB if outward else left - STUB, anchored[0].y)
            while node in used:  # end nodes don't overlap one another
                node = Point(node.x, node.y + PORT_GAP)
            used.add(node)
            if outward:
                points = route(anchored[0], anchored[1], node, "left", obstacles, routes)
            else:
                points = route(node, "right", anchored[0], anchored[1], obstacles, routes)
            span = (0, len(points) - 1)
            if edge.crosses_frame and frame is not None:
                # Solid inside the frame, dotted beyond it (ADR 0021 §4).
                points, at = _split_at(points, frame)
                span = (at, len(points) - 1) if outward else (0, at)
            routes.append(points)
            dotted.append(span)
            nodes.append(node)
        for points, span, node in zip(nudged(routes), dotted, nodes, strict=True):
            self.g.routes.append((points, span))
            self.g.end_nodes.append(node)


def _split_at(points: list[Point], frame: Rect) -> tuple[list[Point], int]:
    """The route with a point where it crosses the frame's edge, and that point's index."""
    for i, (a, b) in enumerate(itertools.pairwise(points)):
        if frame.contains_point(a) == frame.contains_point(b):
            continue
        if a.y == b.y:
            edge = frame.right if max(a.x, b.x) > frame.right else frame.x
            crossing = Point(edge, a.y)
        else:
            edge = frame.bottom if max(a.y, b.y) > frame.bottom else frame.y
            crossing = Point(a.x, edge)
        if crossing in (a, b):
            return points, i + (crossing == b)
        return [*points[: i + 1], crossing, *points[i + 1 :]], i + 1
    return points, 0


def _row(sizes: list[tuple[int, int]]) -> tuple[int, int]:
    """The size of boxes put in one row, a gap apart."""
    if not sizes:
        return (0, 0)
    return (sum(w for w, _ in sizes) + GAP * (len(sizes) - 1), max(h for _, h in sizes))


def _block(rects: list[Rect]) -> tuple[int, int]:
    """The size of laid-out contents, from their origin."""
    if not rects:
        return (0, 0)
    return (max(r.right for r in rects), max(r.bottom for r in rects))
