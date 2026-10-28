"""Geometry for scenes (ADR 0022): sizes, rectangles in scene coordinates, port points and
edge routes, from a view's stored boxes.

This is a stand-in for the layout of phase 3, 3f, behind the interface 3f keeps:
- text is measured with a fixed table until the web app's font is chosen;
- a drawn element without a stored box is placed in rows below its container's stored
  content, in ID order, which is deterministic and overlaps nothing;
- a cluster (ADR 0021 §5) is drawn from its stored boxes when they are all stored, and
  checked; otherwise its shared elements fall back (ADR 0021 §2), until 3f arranges them;
- edges are straight segments, and boxes are grown but don't push (ADR 0022 §6).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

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
ROW_WIDTH = 60  # where provisional placement starts a new row
GAP = 2
STUB = 6  # how far a dotted end reaches beyond what is drawn
LABEL_UNITS_PER_8_CHARS = 7  # a fixed table until the font is chosen (ADR 0022)


@dataclass(frozen=True, slots=True, order=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def contains(self, other: Rect) -> bool:
        return (
            self.x <= other.x
            and self.y <= other.y
            and other.right <= self.right
            and other.bottom <= self.bottom
        )

    def overlaps(self, other: Rect) -> bool:
        return (
            self.x < other.right
            and other.x < self.right
            and self.y < other.bottom
            and other.y < self.bottom
        )

    def intersection(self, other: Rect) -> Rect | None:
        x, y = max(self.x, other.x), max(self.y, other.y)
        right, bottom = min(self.right, other.right), min(self.bottom, other.bottom)
        if right <= x or bottom <= y:
            return None
        return Rect(x, y, right - x, bottom - y)

    def moved(self, dx: int, dy: int) -> Rect:
        return Rect(self.x + dx, self.y + dy, self.width, self.height)


@dataclass(frozen=True, slots=True)
class Point:
    x: int
    y: int


def label_width(label: str) -> int:
    """A label's width in grid units, by the fixed table (ADR 0022 §3)."""
    return -(-len(label) * LABEL_UNITS_PER_8_CHARS // 8)


@dataclass
class Geometry:
    rects: dict[str, Rect] = field(default_factory=dict[str, Rect])  # box → in the scene
    relative: dict[str, Rect] = field(default_factory=dict[str, Rect])  # box → in its container
    provisional: set[str] = field(default_factory=set[str])
    grown: set[str] = field(default_factory=set[str])
    fallbacks: dict[str, str] = field(default_factory=dict[str, str])  # element → parent drawn in
    unarranged: list[frozenset[str]] = field(default_factory=list[frozenset[str]])  # clusters
    problems: list[str] = field(default_factory=list[str])
    ports: dict[str, tuple[Point, str]] = field(default_factory=dict[str, tuple[Point, str]])
    # Per edge: its points, and the range of them (first, last) drawn dotted, if any.
    routes: list[tuple[list[Point], tuple[int, int] | None]] = field(
        default_factory=list[tuple[list[Point], tuple[int, int] | None]]
    )
    end_nodes: list[Point | None] = field(default_factory=list[Point | None])
    origins: dict[frozenset[str], Point] = field(default_factory=dict[frozenset[str], Point])


def arrange(
    model: Model, structure: Structure, label: Callable[[str], str] | None = None
) -> Geometry:
    return _Arranger(model, structure, label or (lambda e: model.elements[e].name)).run()


class _Arranger:
    def __init__(self, model: Model, structure: Structure, label: Callable[[str], str]) -> None:
        self.model = model
        self.s = structure
        self.label = label
        self.g = Geometry()
        self.stored: Mapping[str, Box] = {b.element: b for b in structure.view.boxes}
        self.layout_parent: dict[str, frozenset[str]] = dict(structure.containers)
        self.euler: set[frozenset[str]] = set()

    def run(self) -> Geometry:
        self._clusters()
        children: dict[frozenset[str], list[str]] = {}
        for box in sorted(self.s.boxes):
            children.setdefault(self.layout_parent[box], []).append(box)
        self.children = children
        # Sizes and positions within containers, innermost first.
        self._contents(frozenset())
        for key in sorted(k for k in children if len(k) > 1):
            self._contents(key)
        self._place(frozenset(), Point(0, 0))
        self._ports()
        self._edges()
        return self.g

    # ---- clusters (ADR 0021 §2, §5)

    def _clusters(self) -> None:
        for cluster in self.s.clusters:
            members = set(cluster)
            shared = {
                b
                for b in self.s.drawn
                if len(self.s.parents.get(b, frozenset())) > 1 and self.s.parents[b] <= members
            }
            if all(m in self.stored for m in members | shared) and self._overlapping(cluster):
                self.euler.add(cluster)
                continue
            self.g.unarranged.append(cluster)
            for element in sorted(shared):
                first = self._first_parent(self.s.parents[element])
                self.g.fallbacks[element] = first
                self.layout_parent[element] = frozenset({first})
            names = ", ".join(sorted(members))
            self.g.problems.append(
                f"{names} share descendants, so they should overlap; arranging that needs the "
                "layout of phase 3, 3f, so their shared elements are drawn in one parent each"
            )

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

    # ---- sizes, bottom-up

    def _leaf_size(self, box: str) -> tuple[int, int]:
        ports = [self.model.ports[p] for p in self.model.ports_of(box)]
        inputs = sum(1 for p in ports if p.direction == "consumes")
        outputs = len(ports) - inputs
        width = PADDING + label_width(self.label(box)) + 1 + ICON + PADDING
        height = HEADER + max(inputs, outputs, 1) * PORT_GAP + PADDING
        return max(width, MIN_WIDTH), max(height, MIN_HEIGHT)

    def _contents(self, container: frozenset[str]) -> None:
        """Rectangles of a container's boxes, relative to its inside."""
        placed: list[tuple[str, Rect]] = []
        unplaced: list[str] = []
        for box in self.children.get(container, ()):
            self._contents(frozenset({box}))
            need = self._needed(box)
            stored = self.stored.get(box)
            if box == self.s.frame:
                # The frame isn't a drawn element: it sits at the view's origin, so its
                # contents' positions mean the same centered or focused (ADR 0021 §3, §5).
                self.g.relative[box] = Rect(0, 0, *need)
                placed.append((box, self.g.relative[box]))
                continue
            if stored is None:
                unplaced.append(box)
                self.g.relative[box] = Rect(0, 0, *need)
                continue
            width, height = max(stored.width, need[0]), max(stored.height, need[1])
            if (width, height) != (stored.width, stored.height):
                self.g.grown.add(box)
            rect = Rect(stored.x, stored.y, width, height)
            self.g.relative[box] = rect
            placed.append((box, rect))
        # Euler clusters: a parent grows to hold the shared elements stored beside it.
        for box, rect in list(placed):
            shared = [
                self.g.relative[b]
                for b, _ in placed
                if box in self.s.parents.get(b, frozenset()) and b not in self.g.fallbacks
            ]
            if shared:
                right = max(rect.right, *(r.right + PADDING for r in shared))
                bottom = max(rect.bottom, *(r.bottom + PADDING for r in shared))
                if (right, bottom) != (rect.right, rect.bottom):
                    grown = Rect(rect.x, rect.y, right - rect.x, bottom - rect.y)
                    self.g.relative[box] = grown
                    self.g.grown.add(box)
        # Elements without a stored box: rows below the stored content (provisional).
        y = max((self.g.relative[b].bottom for b, _ in placed), default=0)
        y = y + GAP if placed else 0
        x, row_height = 0, 0
        for box in unplaced:
            width, height = self.g.relative[box].width, self.g.relative[box].height
            if x and x + width > ROW_WIDTH:
                x, y, row_height = 0, y + row_height + GAP, 0
            self.g.relative[box] = Rect(x, y, width, height)
            self.g.provisional.add(box)
            x += width + GAP
            row_height = max(row_height, height)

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

    # ---- ports and edges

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

    def _point(self, end: End, outgoing: bool, index: int) -> Point | None:
        if end.place is None:
            return None
        if end.port is not None and end.port in self.g.ports:
            return self.g.ports[end.port][0]
        rect = self._place_rect(end.place)
        if rect is None:
            return None
        x = rect.right if outgoing else rect.x
        return Point(x, rect.y + HEADER + (index % max(1, rect.height - HEADER)))

    def _edges(self) -> None:
        drawn = list(self.g.rects.values())
        right = max((r.right for r in drawn), default=0)
        left = min((r.x for r in drawn), default=0)
        frame = self.g.rects.get(self.s.frame) if self.s.frame else None
        for index, edge in enumerate(self.s.edges):
            start = self._point(edge.source, True, index)
            end = self._point(edge.target, False, index)
            if start is not None and end is not None:
                self.g.routes.append(([start, end], None))
                self.g.end_nodes.append(None)
                continue
            anchored = start if start is not None else end
            assert anchored is not None
            outward = start is not None
            node = Point(right + STUB if outward else left - STUB, anchored.y)
            points = [anchored, node] if outward else [node, anchored]
            dotted = (0, 1)
            if edge.crosses_frame and frame is not None:
                # Solid inside the frame, dotted beyond it (ADR 0021 §4).
                crossing = Point(frame.right if outward else frame.x, anchored.y)
                points = [anchored, crossing, node] if outward else [node, crossing, anchored]
                dotted = (1, 2) if outward else (0, 1)
            self.g.routes.append((points, dotted))
            self.g.end_nodes.append(node)
