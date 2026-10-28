"""Orthogonal routes between ports, around boxes (ADR 0022 §7).

Simple shapes are tried first, since most edges need nothing else: straight, then a Z with
its vertical leg midway or at the nearest free line, then a U or S around the boxes for
edges that run against their ports' sides. Only if every shape is blocked does a
shortest-path search run, on the sparse grid of lines through obstacles' edges, costing
length and bends (orthogonal connector routing, after Wybrow, Marriott and Stuckey). A
last pass spreads apart segments of different routes that would run on top of each other.
"""

from __future__ import annotations

import heapq
import itertools
from collections.abc import Sequence

from pernocta.layout.shapes import Point, Rect

MARGIN = 1  # how far routes keep from boxes, and leave a port before turning
CROSSING = 40  # a crossing costs this many grid units of length, when choosing a shape
type State = tuple[tuple[int, int], tuple[int, int]]  # a grid point, and the way it was entered
BEND = 6  # a bend costs this many grid units of length, in the search


def route(
    start: Point,
    start_side: str,
    end: Point,
    end_side: str,
    obstacles: Sequence[Rect],
    routed: Sequence[Sequence[Point]] = (),
) -> list[Point]:
    """A route from a port on `start_side` ("left" or "right") of its box to one on
    `end_side` of another, avoiding `obstacles`: of the free shapes, the one crossing the
    fewest `routed` edges, then the shortest, with the fewest bends."""
    out = _away(start, start_side)
    into = _away(end, end_side)
    best: tuple[int, int, list[Point]] | None = None
    for candidate in _shapes(start, out, into, end, start_side, end_side, obstacles):
        if not _free(candidate, obstacles):
            continue
        simple = _simplified(candidate)
        crossed = sum(
            1
            for a, b in itertools.pairwise(simple)
            for other in routed
            for c, d in itertools.pairwise(other)
            if _proper_cross(a, b, c, d)
        )
        score = CROSSING * crossed + _length(simple) + BEND * (len(simple) - 2)
        if best is None or (score, len(simple)) < (best[0], best[1]):
            best = (score, len(simple), simple)
        if crossed == 0 and len(simple) <= 4:
            break  # a Z or better that crosses nothing: the nearest one is chosen
    if best is not None:
        return best[2]
    found = _search(out, into, obstacles, start_side, end_side)
    if found is None:
        return _simplified([start, out, Point(out.x, into.y), into, end])
    return _simplified([start, *found, end])


def _length(points: Sequence[Point]) -> int:
    return sum(abs(b.x - a.x) + abs(b.y - a.y) for a, b in itertools.pairwise(points))


def _proper_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    """Whether two axis-parallel segments cross at a point inside both."""
    if (a.x == b.x) == (c.x == d.x):
        return False
    vertical, horizontal = ((a, b), (c, d)) if a.x == b.x else ((c, d), (a, b))
    x = vertical[0].x
    y = horizontal[0].y
    low_y, high_y = sorted((vertical[0].y, vertical[1].y))
    low_x, high_x = sorted((horizontal[0].x, horizontal[1].x))
    return low_x < x < high_x and low_y < y < high_y


def _away(point: Point, side: str) -> Point:
    return Point(point.x + (MARGIN if side == "right" else -MARGIN), point.y)


def _shapes(
    start: Point,
    out: Point,
    into: Point,
    end: Point,
    start_side: str,
    end_side: str,
    obstacles: Sequence[Rect],
) -> list[list[Point]]:
    shapes: list[list[Point]] = []
    forward = (start_side == "right" and out.x <= into.x) or (
        start_side == "left" and out.x >= into.x
    )
    if forward and start_side != end_side:
        if start.y == end.y:
            shapes.append([start, end])
        ideal = (out.x + into.x) // 2
        low, high = sorted((out.x, into.x))
        lines = {ideal} | {
            x for r in obstacles for x in (r.x - MARGIN, r.right + MARGIN) if low <= x <= high
        }
        for x in sorted(lines, key=lambda x: (abs(x - ideal), x)):
            shapes.append([start, Point(x, start.y), Point(x, end.y), end])
    # Around: out of the start, along a free horizontal line, and into the end.
    top = min([start.y, end.y, *(r.y for r in obstacles)], default=start.y) - MARGIN
    bottom = max([start.y, end.y, *(r.bottom for r in obstacles)], default=start.y) + MARGIN
    middle = (start.y + end.y) // 2
    for y in (middle, top, bottom):
        shapes.append([start, out, Point(out.x, y), Point(into.x, y), into, end])
    if start_side == end_side:
        edge = (max if start_side == "right" else min)(out.x, into.x)
        shapes.append([start, Point(edge, start.y), Point(edge, end.y), end])
    return shapes


def _crosses(a: Point, b: Point, rect: Rect) -> bool:
    """Whether an axis-parallel segment passes through a rectangle's inside."""
    if a.x == b.x:
        low, high = sorted((a.y, b.y))
        return rect.x < a.x < rect.right and low < rect.bottom and rect.y < high
    low, high = sorted((a.x, b.x))
    return rect.y < a.y < rect.bottom and low < rect.right and rect.x < high


def _free(points: Sequence[Point], obstacles: Sequence[Rect]) -> bool:
    return not any(_crosses(a, b, r) for a, b in itertools.pairwise(points) for r in obstacles)


def _simplified(points: Sequence[Point]) -> list[Point]:
    """Without repeated points and points in the middle of a straight line."""
    kept: list[Point] = []
    for p in points:
        if kept and kept[-1] == p:
            continue
        if len(kept) >= 2:
            a, b = kept[-2], kept[-1]
            if (a.x == b.x == p.x) or (a.y == b.y == p.y):
                kept[-1] = p
                continue
        kept.append(p)
    return kept


def _search(
    out: Point,
    into: Point,
    obstacles: Sequence[Rect],
    start_side: str,
    end_side: str,
) -> list[Point] | None:
    """The cheapest orthogonal path from `out` to `into` on the grid of lines through
    obstacles' edges, costing length plus `BEND` per bend; None if there is none. The
    obstacles near the two ends are tried first, then all of them."""
    low_x, high_x = sorted((out.x, into.x))
    low_y, high_y = sorted((out.y, into.y))
    near = Rect(low_x - 20, low_y - 20, high_x - low_x + 40, high_y - low_y + 40)
    local = [r for r in obstacles if r.overlaps(near)]
    found = _grid_search(out, into, local, start_side, end_side)
    if found is not None and _free(found, obstacles):
        return found
    if len(local) == len(obstacles):
        return found
    return _grid_search(out, into, obstacles, start_side, end_side)


def _grid_search(
    out: Point,
    into: Point,
    obstacles: Sequence[Rect],
    start_side: str,
    end_side: str,
) -> list[Point] | None:
    xs = sorted({out.x, into.x, *(v for r in obstacles for v in (r.x - MARGIN, r.right + MARGIN))})
    ys = sorted({out.y, into.y, *(v for r in obstacles for v in (r.y - MARGIN, r.bottom + MARGIN))})
    x_at = {x: n for n, x in enumerate(xs)}
    y_at = {y: n for n, y in enumerate(ys)}
    blocked: dict[tuple[int, int, int, int], bool] = {}

    def open_step(a: Point, b: Point) -> bool:
        key = (a.x, a.y, b.x, b.y)
        if key not in blocked:
            blocked[key] = any(
                r.x < b.x < r.right and r.y < b.y < r.bottom for r in obstacles
            ) or any(_crosses(a, b, r) for r in obstacles)
        return not blocked[key]

    start = (x_at[out.x], y_at[out.y])
    goal = (x_at[into.x], y_at[into.y])
    start_direction = (1, 0) if start_side == "right" else (-1, 0)
    queue: list[tuple[int, int, State]] = [(0, 0, (start, start_direction))]
    best: dict[State, int] = {(start, start_direction): 0}
    parent: dict[State, State | None] = {(start, start_direction): None}
    counter = itertools.count(1)
    while queue:
        spent, _, state = heapq.heappop(queue)
        if spent > best.get(state, spent):
            continue
        (i, j), direction = state
        if (i, j) == goal:
            cells: list[Point] = []
            current: State | None = state
            while current is not None:
                (ci, cj), _ = current
                cells.append(Point(xs[ci], ys[cj]))
                current = parent[current]
            return list(reversed(cells))
        here = Point(xs[i], ys[j])
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nj = i + dx, j + dy
            if not (0 <= ni < len(xs) and 0 <= nj < len(ys)):
                continue
            nxt = Point(xs[ni], ys[nj])
            if not open_step(here, nxt):
                continue
            cost = spent + abs(nxt.x - here.x) + abs(nxt.y - here.y)
            cost += BEND if (dx, dy) != direction else 0
            new_state: State = ((ni, nj), (dx, dy))
            if cost < best.get(new_state, cost + 1):
                best[new_state] = cost
                parent[new_state] = state
                heapq.heappush(queue, (cost, next(counter), new_state))
    del end_side
    return None


def nudged(routes: Sequence[list[Point]]) -> list[list[Point]]:
    """Routes with interior segments that would lie on top of another route's spread
    apart by one grid unit each, in route order (ADR 0022 §7)."""
    result = [list(r) for r in routes]
    taken: dict[tuple[str, int], list[tuple[int, int]]] = {}
    for points in result:
        for i in range(1, len(points) - 2):
            a, b = points[i], points[i + 1]
            vertical = a.x == b.x
            fixed = a.x if vertical else a.y
            span = tuple(sorted((a.y, b.y) if vertical else (a.x, b.x)))
            for offset in (0, 1, -1, 2, -2, 3, -3):
                key = ("v" if vertical else "h", fixed + offset)
                if not any(s[0] < span[1] and span[0] < s[1] for s in taken.get(key, [])):
                    break
            else:
                offset = 0
            key = ("v" if vertical else "h", fixed + offset)
            taken.setdefault(key, []).append((span[0], span[1]))
            if offset:
                if vertical:
                    points[i], points[i + 1] = Point(a.x + offset, a.y), Point(b.x + offset, b.y)
                else:
                    points[i], points[i + 1] = Point(a.x, a.y + offset), Point(b.x, b.y + offset)
    return result
