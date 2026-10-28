"""Laying out one level: the boxes inside one container, as if new (ADR 0022 §5).

A layered start, then local search on the cost (`layout.cost`). Positions are top-left
corners relative to the container's inside, in grid units, never negative.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pernocta.layout import cost
from pernocta.layout.order import is_directed, layers, order
from pernocta.layout.shapes import Point, Rect, around

GAP = 2  # between boxes
COLUMN_GAP = cost.TARGET_LENGTH  # between layers, so neighbouring edges are near the target
ROW_WIDTH = 60  # unconnected boxes wrap to a new row here
PASSES = 4
MOVES = (2, 0), (-2, 0), (0, 2), (0, -2), (4, 0), (-4, 0), (0, 4), (0, -4)
IN, OUT = "\x01in", "\x01out"  # the container's boundary, for edges that leave it


@dataclass(frozen=True)
class Level:
    positions: dict[str, Point]
    directed: bool


def lay_out(
    sizes: Mapping[str, tuple[int, int]],
    edges: Sequence[tuple[str, str]],
    leaving: Sequence[tuple[str, str]] = (),
    budget: int | None = None,
) -> Level:
    """`edges` join boxes of the level, `leaving` are (box, "in" or "out") for edges to and
    from the container's boundary."""
    nodes = sorted(sizes)
    # In a canonical order, so the layout doesn't depend on the order inputs came in.
    inner = sorted((u, v) for u, v in edges if u in sizes and v in sizes and u != v)
    leaving = sorted(leaving)
    directed = is_directed(nodes, inner)
    graph = list(inner)
    if directed:
        graph += [(IN, b) for b, way in leaving if way == "in" and b in sizes]
        graph += [(b, OUT) for b, way in leaving if way == "out" and b in sizes]
    layer = layers([*nodes, IN, OUT], graph, directed)
    if directed:
        _pin_boundary(layer)
    ordered = order(layer, graph, directed)
    positions = _coordinates(ordered.layers, ordered.links, sizes)
    connected = [n for n in nodes if n in positions]
    loose = [n for n in nodes if n not in positions]
    _rows_below(positions, loose, sizes)
    _normalise(positions)
    search = _Search(positions, sizes, inner, directed)
    search.run(budget if budget is not None else 40 * len(nodes) + 100, movable=connected)
    _normalise(search.positions)
    return Level(search.positions, directed)


def _pin_boundary(layer: dict[str, int]) -> None:
    """The boundary's virtual nodes go first and last."""
    if IN in layer:
        layer[IN] = -1
    if OUT in layer:
        layer[OUT] = max((v for k, v in layer.items() if k != OUT), default=0) + 1
    low = min(layer.values(), default=0)
    for key in layer:
        layer[key] -= low


def _coordinates(
    rows: list[list[str]], links: list[tuple[str, str]], sizes: Mapping[str, tuple[int, int]]
) -> dict[str, Point]:
    """Columns from layers; within each, boxes aligned towards their neighbours' median,
    keeping their order (the priority method)."""

    def size(node: str) -> tuple[int, int]:
        return sizes.get(node, (0, 0))

    xs: list[int] = []
    x = 0
    for row in rows:
        xs.append(x)
        width = max((size(n)[0] for n in row), default=0)
        x += width + COLUMN_GAP
    ys: dict[str, int] = {}
    for row in rows:
        y = 0
        for node in row:
            ys[node] = y
            y += size(node)[1] + (GAP if size(node)[1] else 0)
    neighbours: defaultdict[str, list[str]] = defaultdict(list)
    for a, b in links:
        neighbours[a].append(b)
        neighbours[b].append(a)
    for _ in range(PASSES):
        for row in rows:
            wanted: dict[str, int] = {}
            for node in row:
                centres = sorted(ys[m] + size(m)[1] // 2 for m in neighbours[node] if m in ys)
                if centres:
                    wanted[node] = centres[(len(centres) - 1) // 2] - size(node)[1] // 2
                else:
                    wanted[node] = ys[node]
            floor = 0
            for node in row:
                ys[node] = max(wanted[node], floor)
                floor = ys[node] + size(node)[1] + (GAP if size(node)[1] else 0)
    return {
        node: Point(xs[i], ys[node]) for i, row in enumerate(rows) for node in row if node in sizes
    }


def _rows_below(
    positions: dict[str, Point], loose: list[str], sizes: Mapping[str, tuple[int, int]]
) -> None:
    """Boxes with no connections here, after the connected ones, in rows, in key order."""
    if not loose:
        return
    if positions:
        block = around([Rect(p.x, p.y, *sizes[n]) for n, p in positions.items()])
        y, limit = block.bottom + GAP, max(block.width, ROW_WIDTH)
    else:
        y, limit = 0, ROW_WIDTH
    x, row_height = 0, 0
    for node in loose:
        width, height = sizes[node]
        if x and x + width > limit:
            x, y, row_height = 0, y + row_height + GAP, 0
        positions[node] = Point(x, y)
        x += width + GAP
        row_height = max(row_height, height)


def _normalise(positions: dict[str, Point]) -> None:
    if not positions:
        return
    dx = -min(p.x for p in positions.values())
    dy = -min(p.y for p in positions.values())
    for node, p in positions.items():
        positions[node] = Point(p.x + dx, p.y + dy)


class _Search:
    """Local search on the cost (ADR 0022 §5), with edges estimated as straight lines from
    the right side of their source to the left side of their target. Rectangles are kept
    as integer tuples, updated as boxes move."""

    def __init__(
        self,
        positions: dict[str, Point],
        sizes: Mapping[str, tuple[int, int]],
        edges: Sequence[tuple[str, str]],
        directed: bool,
    ) -> None:
        self.positions = positions
        self.sizes = sizes
        self.edges = list(edges)
        self.directed = directed
        self.touching: defaultdict[str, list[int]] = defaultdict(list)
        for index, (u, v) in enumerate(self.edges):
            self.touching[u].append(index)
            self.touching[v].append(index)
        self.boxes = {n: self._box(n, p) for n, p in positions.items()}
        self.segments = [self.segment(i) for i in range(len(self.edges))]

    def _box(self, node: str, at: Point) -> tuple[int, int, int, int]:
        width, height = self.sizes[node]
        return at.x, at.y, at.x + width, at.y + height

    def segment(self, index: int) -> tuple[Point, Point]:
        u, v = self.edges[index]
        _, ay, ar, ab = self.boxes[u]
        bx, by, _, bb = self.boxes[v]
        return Point(ar, (ay + ab) // 2), Point(bx, (by + bb) // 2)

    def moved(self, node: str, at: Point) -> None:
        self.positions[node] = at
        self.boxes[node] = self._box(node, at)
        for i in self.touching[node]:
            self.segments[i] = self.segment(i)

    def local(self, node: str) -> int:
        """The cost terms that move with one node: its edges, and the area."""
        total = 0
        segments = self.segments
        for i in self.touching[node]:
            a, b = segments[i]
            total += cost.W_LENGTH * cost.length_cost(cost.manhattan(a, b))
            if self.directed and b.x < a.x:
                total += cost.W_AGAINST
            ends = {*self.edges[i]}
            for j, (c, d) in enumerate(segments):
                if j != i and not ends & {*self.edges[j]} and cost.segments_cross(a, b, c, d):
                    total += cost.W_CROSSING
        boxes = self.boxes.values()
        width = max(b[2] for b in boxes) - min(b[0] for b in boxes)
        height = max(b[3] for b in boxes) - min(b[1] for b in boxes)
        return total + width * height // cost.W_AREA_PER

    def fits(self, node: str, at: Point) -> bool:
        if at.x < 0 or at.y < 0:
            return False
        x, y, right, bottom = self._box(node, at)
        half = GAP // 2
        x, y, right, bottom = x - half, y - half, right + half, bottom + half
        for other, (ox, oy, oright, obottom) in self.boxes.items():
            if other == node:
                continue
            if (
                x < oright + half
                and ox - half < right
                and y < obottom + half
                and oy - half < bottom
            ):
                return False
        return True

    def run(self, budget: int, movable: Sequence[str]) -> None:
        tried = 0
        improved = True
        while improved and tried < budget:
            improved = False
            for node in movable:
                before = self.local(node)
                start = self.positions[node]
                for dx, dy in MOVES:
                    tried += 1
                    candidate = Point(start.x + dx, start.y + dy)
                    if not self.fits(node, candidate):
                        continue
                    self.moved(node, candidate)
                    after = self.local(node)
                    if after < before:
                        before, start, improved = after, candidate, True
                    else:
                        self.moved(node, start)
                    if tried >= budget:
                        return
