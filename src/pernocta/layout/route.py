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
from collections import defaultdict
from collections.abc import Iterator, Sequence

from pernocta.layout.shapes import Point, Rect

MARGIN = 1  # how far routes keep from boxes, and leave a port before turning
CROSSING = 40  # a crossing costs this many grid units of length, when choosing a shape
ALONG = CROSSING  # running along a border hides it: priced as a crossing (a dearer price
# cost more crossings than it saved borders, on the yardstick's graphs, 2026-10-29)
TOUCH = 3 * CROSSING  # two routes overlapping, or one's corner on the other: ambiguous
type State = tuple[tuple[int, int], tuple[int, int]]  # a grid point, and the way it was entered
BEND = 6  # a bend costs this many grid units of length, in the search
SIDES = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}  # the way out
_FLIP = {"left": "top", "right": "bottom", "top": "left", "bottom": "right"}  # transposed
SEARCH_BUDGET = 20_000  # states a search expands before it gives up (no route, most often)
AROUND = 8  # heights tried for a route around the boxes in its way, before searching


def route(
    start: Point,
    start_side: str,
    end: Point,
    end_side: str,
    obstacles: Sequence[Rect],
    routed: Sequence[Sequence[Point]] = (),
    containers: Sequence[Rect] = (),
) -> list[Point]:
    """A route from a port on `start_side` (left, right, top or bottom) of its box to one
    on `end_side` of another (see `shaped`), or, if no simple shape is free, the cheapest
    path the grid search finds."""
    found = shaped(start, start_side, end, end_side, obstacles, routed, containers, search=True)
    assert found is not None
    return found


def shaped(
    start: Point,
    start_side: str,
    end: Point,
    end_side: str,
    obstacles: Sequence[Rect],
    routed: Sequence[Sequence[Point]] = (),
    containers: Sequence[Rect] = (),
    search: bool = False,
    drawn: list[Segment] | None = None,
) -> list[Point] | None:
    """A route from a port on `start_side` (left, right, top or bottom) of its box to one
    on `end_side` of another, leaving and entering across those sides and avoiding
    `obstacles`: of the free shapes, the one crossing the fewest `routed` edges and running
    along the fewest borders (of obstacles, and of the `containers` it may run inside),
    then the shortest, with the fewest bends; None if no simple shape is free, unless
    `search` asks for the grid search then."""
    if start_side in ("top", "bottom") and end_side in ("top", "bottom"):
        # Both vertical: the horizontal case, transposed.
        found = shaped(
            _t(start),
            _FLIP[start_side],
            _t(end),
            _FLIP[end_side],
            [_tr(r) for r in obstacles],
            [[_t(p) for p in r] for r in routed],
            [_tr(r) for r in containers],
            search,
        )
        return None if found is None else [_t(p) for p in found]
    # (`drawn`, segments built by the caller for many calls, is ignored when transposing.)
    out = _away(start, start_side)
    into = _away(end, end_side)
    best: tuple[int, int, list[Point]] | None = None
    if start_side in ("left", "right") and end_side in ("left", "right"):
        shapes = _shapes(start, out, into, end, start_side, end_side, obstacles)
    else:
        shapes = _mixed(start, out, into, end, start_side)
    blocking = _bounds(obstacles)
    bordered = _bounds([*obstacles, *containers])
    if drawn is None:
        drawn = _segments(routed, {start, end})
    for candidate in shapes:
        if not _clear(candidate, blocking):
            continue
        simple = simplified(candidate)
        if not _across(simple, start_side, end_side):
            continue
        crossed, touched = _meetings(simple, drawn)
        along = _alongs(simple, bordered)
        score = CROSSING * crossed + ALONG * along + TOUCH * touched + _length(simple)
        score += BEND * (len(simple) - 2)
        if best is None or (score, len(simple)) < (best[0], best[1]):
            best = (score, len(simple), simple)
        if crossed == 0 and along == 0 and touched == 0 and len(simple) <= 4:
            break  # a Z or better that crosses nothing: the nearest one is chosen
    if best is not None or not search:
        return best[2] if best is not None else None
    found = _search(out, into, obstacles, start_side, end_side, routed)
    if found is None:
        return simplified([start, out, Point(out.x, into.y), into, end])
    return simplified([start, *found, end])


type Segment = tuple[int, int, int, int, Point, Point, bool]  # bounds, ends, exempt


def segments(routed: Sequence[Sequence[Point]], port: Point) -> list[Segment]:
    """The segments of `routed`, built once for routes from `port` tried many ways
    (`shaped`'s `drawn`)."""
    return _segments(routed, {port})


def _segments(routed: Sequence[Sequence[Point]], ends: set[Point]) -> list[Segment]:
    """The segments drawn so far, with their bounds, and whether a route from or to one of
    `ends` (the same port) is exempt from touching."""
    found: list[Segment] = []
    for other in routed:
        if len(other) < 2:
            continue
        exempt = bool(ends & {other[0], other[-1]})
        for c, d in itertools.pairwise(other):
            if c != d:
                x0, x1 = (c.x, d.x) if c.x <= d.x else (d.x, c.x)
                y0, y1 = (c.y, d.y) if c.y <= d.y else (d.y, c.y)
                found.append((x0, x1, y0, y1, c, d, exempt))
    return found


def _meetings(points: Sequence[Point], drawn: Sequence[Segment]) -> tuple[int, int]:
    """How often a route crosses segments drawn so far, and how often it touches them.
    An axis-parallel segment is its own bounding box, so two segments meet exactly when
    their boxes do; meeting other than by crossing at right angles is touching."""
    crossed = touched = 0
    for a, b in itertools.pairwise(points):
        if a == b:
            continue
        ax0, ax1, ay0, ay1 = _box(a, b)
        for x0, x1, y0, y1, c, d, exempt in drawn:
            if x1 < ax0 or x0 > ax1 or y1 < ay0 or y0 > ay1:
                continue
            if _proper_cross(a, b, c, d):
                crossed += 1
            elif not exempt:
                touched += 1
    return crossed, touched


def own_cost(points: Sequence[Point], borders: Sequence[Rect]) -> int:
    """What a route costs by itself: its length, its bends, and the borders (of `borders`)
    it runs along."""
    return (
        _length(points) + BEND * max(0, len(points) - 2) + ALONG * _alongs(points, _bounds(borders))
    )


def pair_cost(first: Sequence[Point], second: Sequence[Point]) -> int:
    """What two routes cost together: their crossings, and their touches unless they share
    a port."""
    if len(first) < 2 or len(second) < 2:
        return 0
    crossed, touched = _meetings(first, _segments([second], {first[0], first[-1]}))
    return CROSSING * crossed + TOUCH * touched


def touches(points: Sequence[Point], routed: Sequence[Sequence[Point]]) -> int:
    """How often a route touches routes already drawn, where a reader couldn't tell them
    apart: running along one, or a corner or end on one. Crossing at right angles isn't
    touching; and routes from or to the same port may share a trunk and branch, as a
    tree does, so they aren't compared."""
    if len(points) < 2:
        return 0
    return _meetings(points, _segments(routed, {points[0], points[-1]}))[1]


def cost(
    points: Sequence[Point],
    obstacles: Sequence[Rect],
    routed: Sequence[Sequence[Point]] = (),
    containers: Sequence[Rect] = (),
) -> int:
    """What a route costs, as `route` weighs its shapes: crossings, borders run along,
    boxes passed through (very dear), length and bends."""
    segments = list(itertools.pairwise(points))
    crossed = sum(
        1
        for a, b in segments
        for other in routed
        for c, d in itertools.pairwise(other)
        if _proper_cross(a, b, c, d)
    )
    along = sum(1 for a, b in segments for r in (*obstacles, *containers) if _along(a, b, r))
    through = sum(1 for a, b in segments for r in obstacles if _crosses(a, b, r))
    return (
        CROSSING * crossed
        + ALONG * along
        + TOUCH * touches(points, routed)
        + 100 * CROSSING * through
        + _length(points)
        + BEND * max(0, len(points) - 2)
    )


def _t(point: Point) -> Point:
    return Point(point.y, point.x)


def _tr(rect: Rect) -> Rect:
    return Rect(rect.y, rect.x, rect.height, rect.width)


def _direction(a: Point, b: Point) -> tuple[int, int]:
    return ((b.x > a.x) - (b.x < a.x), (b.y > a.y) - (b.y < a.y))


def _across(points: Sequence[Point], start_side: str, end_side: str) -> bool:
    """Whether a route leaves its start, and enters its end, across their sides."""
    if len(points) < 2:
        return False
    leaving = _direction(points[0], points[1])
    entering = _direction(points[-2], points[-1])
    dx, dy = SIDES[end_side]
    return leaving == SIDES[start_side] and entering == (-dx, -dy)


def _mixed(start: Point, out: Point, into: Point, end: Point, start_side: str) -> list[list[Point]]:
    """Shapes from a horizontal side to a vertical one, or back: an L, then two Zs."""
    corner = Point(end.x, start.y) if start_side in ("left", "right") else Point(start.x, end.y)
    return [
        [start, corner, end],
        [start, out, Point(out.x, into.y), into, end],
        [start, out, Point(into.x, out.y), into, end],
    ]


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
    dx, dy = SIDES[side]
    return Point(point.x + MARGIN * dx, point.y + MARGIN * dy)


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
    # Around: out of the start, along a free horizontal line, and into the end: midway,
    # just above or below each box in the way (nearest first), or past them all.
    low, high = sorted((out.x, into.x))
    in_way = [r for r in obstacles if r.x < high and low < r.right]
    top = min([start.y, end.y, *(r.y for r in in_way)], default=start.y) - MARGIN
    bottom = max([start.y, end.y, *(r.bottom for r in in_way)], default=start.y) + MARGIN
    middle = (start.y + end.y) // 2
    heights = {middle, top, bottom} | {y for r in in_way for y in (r.y - MARGIN, r.bottom + MARGIN)}
    for y in sorted(heights, key=lambda y: (abs(y - middle), y))[:AROUND]:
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


def _along(a: Point, b: Point, rect: Rect) -> bool:
    """Whether an axis-parallel segment runs along one of a rectangle's sides, hiding its
    border. Touching a side, as a route does at a port, is fine."""
    if a.x == b.x:
        low, high = sorted((a.y, b.y))
        return a.x in (rect.x, rect.right) and low < rect.bottom and rect.y < high
    low, high = sorted((a.x, b.x))
    return a.y in (rect.y, rect.bottom) and low < rect.right and rect.x < high


def _free(points: Sequence[Point], obstacles: Sequence[Rect]) -> bool:
    return _clear(points, _bounds(obstacles))


type Bounds = list[tuple[int, int, int, int]]  # each rectangle's left, right, top, bottom


def _bounds(rects: Sequence[Rect]) -> Bounds:
    return [(r.x, r.x + r.width, r.y, r.y + r.height) for r in rects]


def _clear(points: Sequence[Point], bounds: Bounds) -> bool:
    """`_free`, for rectangles given as bounds: the same test, inline, as it runs often."""
    for a, b in itertools.pairwise(points):
        if a.x == b.x:
            x, low, high = a.x, min(a.y, b.y), max(a.y, b.y)
            for x0, x1, y0, y1 in bounds:
                if x0 < x < x1 and low < y1 and y0 < high:
                    return False
        else:
            y, low, high = a.y, min(a.x, b.x), max(a.x, b.x)
            for x0, x1, y0, y1 in bounds:
                if y0 < y < y1 and low < x1 and x0 < high:
                    return False
    return True


def _alongs(points: Sequence[Point], bounds: Bounds) -> int:
    """How many times a route runs along a rectangle's side (`_along`), inline."""
    found = 0
    for a, b in itertools.pairwise(points):
        if a.x == b.x:
            x, low, high = a.x, min(a.y, b.y), max(a.y, b.y)
            found += sum(1 for x0, x1, y0, y1 in bounds if x in (x0, x1) and low < y1 and y0 < high)
        else:
            y, low, high = a.y, min(a.x, b.x), max(a.x, b.x)
            found += sum(1 for x0, x1, y0, y1 in bounds if y in (y0, y1) and low < x1 and x0 < high)
    return found


def simplified(points: Sequence[Point]) -> list[Point]:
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
    routed: Sequence[Sequence[Point]] = (),
) -> list[Point] | None:
    """The cheapest orthogonal path from `out` to `into` on the grid of lines through
    obstacles' edges, costing length plus `BEND` per bend, found by A* with the Manhattan
    distance as its estimate; None if there is none. The
    obstacles near the two ends are tried first, then all of them."""
    low_x, high_x = sorted((out.x, into.x))
    low_y, high_y = sorted((out.y, into.y))
    near = Rect(low_x - 20, low_y - 20, high_x - low_x + 40, high_y - low_y + 40)
    local = [r for r in obstacles if r.overlaps(near)]
    found = _grid_search(out, into, local, start_side, end_side, routed)
    if found is not None and _free(found, obstacles):
        return found
    if len(local) == len(obstacles):
        return found
    return _grid_search(out, into, obstacles, start_side, end_side, routed)


class _Index:
    """Obstacles by the cells of a coarse grid they touch, so a step is checked against the
    boxes near it only."""

    CELL = 16  # grid units

    def __init__(self, rects: Sequence[Rect]) -> None:
        self.cells: defaultdict[tuple[int, int], list[tuple[int, int, int, int]]] = defaultdict(
            list
        )
        size = self.CELL
        for x0, x1, y0, y1 in _bounds(rects):
            for cx in range(x0 // size, x1 // size + 1):
                for cy in range(y0 // size, y1 // size + 1):
                    self.cells[(cx, cy)].append((x0, x1, y0, y1))

    def near(self, a: Point, b: Point) -> Iterator[tuple[int, int, int, int]]:
        """The obstacles' bounds in the cells the segment from `a` to `b` touches (some
        twice)."""
        size = self.CELL
        low_x, high_x = sorted((a.x, b.x))
        low_y, high_y = sorted((a.y, b.y))
        for cx in range(low_x // size, high_x // size + 1):
            for cy in range(low_y // size, high_y // size + 1):
                yield from self.cells.get((cx, cy), ())


def _grid_search(
    out: Point,
    into: Point,
    obstacles: Sequence[Rect],
    start_side: str,
    end_side: str,
    routed: Sequence[Sequence[Point]] = (),
) -> list[Point] | None:
    # Segments already drawn, by the line they lie on, to price running along them.
    rows: defaultdict[int, list[tuple[int, int]]] = defaultdict(list)
    columns: defaultdict[int, list[tuple[int, int]]] = defaultdict(list)
    for other in routed:
        for c, d in itertools.pairwise(other):
            if c.y == d.y and c.x != d.x:
                rows[c.y].append((min(c.x, d.x), max(c.x, d.x)))
            elif c.x == d.x and c.y != d.y:
                columns[c.x].append((min(c.y, d.y), max(c.y, d.y)))

    def along_routed(x0: int, y0: int, x1: int, y1: int) -> bool:
        if y0 == y1:
            low, high = (x0, x1) if x0 < x1 else (x1, x0)
            return any(lo < high and low < hi for lo, hi in rows.get(y0, ()))
        low, high = (y0, y1) if y0 < y1 else (y1, y0)
        return any(lo < high and low < hi for lo, hi in columns.get(x0, ()))

    xs = sorted({out.x, into.x, *(v for r in obstacles for v in (r.x - MARGIN, r.right + MARGIN))})
    ys = sorted({out.y, into.y, *(v for r in obstacles for v in (r.y - MARGIN, r.bottom + MARGIN))})
    x_at = {x: n for n, x in enumerate(xs)}
    y_at = {y: n for n, y in enumerate(ys)}
    blocked: dict[tuple[int, int, int, int], bool] = {}
    index = _Index(obstacles)
    for end in (out, into):
        if any(x0 < end.x < x1 and y0 < end.y < y1 for x0, x1, y0, y1 in index.near(end, end)):
            return None  # an end inside a box: nothing reaches it

    def open_step(ax: int, ay: int, bx: int, by: int) -> bool:
        """Whether a step between neighbouring grid points stays out of every box."""
        key = (ax, ay, bx, by)
        found = blocked.get(key)
        if found is None:
            near = index.near(Point(ax, ay), Point(bx, by))
            if ax == bx:
                low, high = (ay, by) if ay < by else (by, ay)
                found = any(x0 < ax < x1 and low < y1 and y0 < high for x0, x1, y0, y1 in near)
            else:
                low, high = (ax, bx) if ax < bx else (bx, ax)
                found = any(y0 < ay < y1 and low < x1 and x0 < high for x0, x1, y0, y1 in near)
            blocked[key] = found
        return not found

    start = (x_at[out.x], y_at[out.y])
    goal = (x_at[into.x], y_at[into.y])
    start_direction = SIDES[start_side]
    tx, ty = into.x, into.y
    width, height = len(xs), len(ys)

    def estimate(x: int, y: int, direction: tuple[int, int]) -> int:
        """A* estimate, never above the true cost: the Manhattan distance, and the bends
        no route from here can avoid (none heading straight at the goal, one when heading
        along a way it must go or across its only one, else two)."""
        sx, sy = (tx > x) - (tx < x), (ty > y) - (ty < y)
        distance = abs(tx - x) + abs(ty - y)
        if (sx, sy) == (0, 0) or direction == (sx, sy):
            return distance
        if (sx != 0 and direction == (sx, 0)) or (sy != 0 and direction == (0, sy)):
            return distance + BEND
        if (sx == 0) != (sy == 0) and (direction[0] == 0) == (sx != 0):
            return distance + BEND  # across the only way it must go: one turn
        return distance + 2 * BEND

    queue: list[tuple[int, int, int, State]] = [
        (estimate(out.x, out.y, start_direction), 0, 0, (start, start_direction))
    ]
    best: dict[State, int] = {(start, start_direction): 0}
    parent: dict[State, State | None] = {(start, start_direction): None}
    counter = itertools.count(1)
    for _ in range(SEARCH_BUDGET):
        if not queue:
            break
        _, _, spent, state = heapq.heappop(queue)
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
        hx, hy = xs[i], ys[j]
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nj = i + dx, j + dy
            if not (0 <= ni < width and 0 <= nj < height):
                continue
            nx, ny = xs[ni], ys[nj]
            if not open_step(hx, hy, nx, ny):
                continue
            cost = spent + abs(nx - hx) + abs(ny - hy)
            if (dx, dy) != direction:
                cost += BEND
            if along_routed(hx, hy, nx, ny):
                cost += TOUCH
            new_state: State = ((ni, nj), (dx, dy))
            if cost < best.get(new_state, cost + 1):
                best[new_state] = cost
                parent[new_state] = state
                heapq.heappush(
                    queue, (cost + estimate(nx, ny, (dx, dy)), next(counter), cost, new_state)
                )
    del end_side
    return None


def nudged(
    routes: Sequence[list[Point]],
    obstacles: Sequence[Sequence[Rect]] = (),
    containers: Sequence[Sequence[Rect]] = (),
) -> list[list[Point]]:
    """Routes with interior segments moved a grid unit or a few, in route order (ADR 0022
    §7): off another route's segment on the same line, and off another route's corners and
    ends, or theirs off it. With each route's `obstacles` and `containers`, a segment is
    never moved into a box or onto a border. Of the moves that keep it clear of boxes, the
    one touching fewest other routes is taken, the smallest first."""
    result = [list(r) for r in routes]
    taken: dict[tuple[str, int], list[tuple[int, int]]] = {}
    for index, points in enumerate(result):
        blocks = obstacles[index] if index < len(obstacles) else ()
        around = containers[index] if index < len(containers) else ()
        others = _segments([r for j, r in enumerate(result) if j != index], {points[0], points[-1]})
        for i in range(1, len(points) - 2):
            a, b = points[i], points[i + 1]
            vertical = a.x == b.x
            fixed = a.x if vertical else a.y
            span = tuple(sorted((a.y, b.y) if vertical else (a.x, b.x)))
            best: tuple[int, int] | None = None  # touches, offset
            for rank, offset in enumerate((0, 1, -1, 2, -2, 3, -3)):
                key = ("v" if vertical else "h", fixed + offset)
                if any(s[0] < span[1] and span[0] < s[1] for s in taken.get(key, [])):
                    continue
                if offset and not _movable(points, i, offset, vertical, blocks, around):
                    continue
                moved = [points[i - 1], _moved(a, offset, vertical), _moved(b, offset, vertical)]
                local = [*moved, points[i + 2]]
                found = _meetings(local, others)[1]
                if best is None or (found, rank) < (best[0], _rank(best[1])):
                    best = (found, offset)
                if found == 0:
                    break
            offset = 0 if best is None else best[1]
            key = ("v" if vertical else "h", fixed + offset)
            taken.setdefault(key, []).append((span[0], span[1]))
            if offset:
                points[i], points[i + 1] = _moved(a, offset, vertical), _moved(b, offset, vertical)
    return result


def _rank(offset: int) -> int:
    return (0, 1, -1, 2, -2, 3, -3).index(offset)


def _box(a: Point, b: Point) -> tuple[int, int, int, int]:
    return (min(a.x, b.x), max(a.x, b.x), min(a.y, b.y), max(a.y, b.y))


def _moved(point: Point, offset: int, vertical: bool) -> Point:
    return Point(point.x + offset, point.y) if vertical else Point(point.x, point.y + offset)


def _movable(
    points: Sequence[Point],
    i: int,
    offset: int,
    vertical: bool,
    blocks: Sequence[Rect],
    containers: Sequence[Rect] = (),
) -> bool:
    """Whether moving segment `i` by `offset` keeps it, and the two segments it joins, out
    of every box and off every border."""
    a, b = _moved(points[i], offset, vertical), _moved(points[i + 1], offset, vertical)
    local = [points[i - 1], a, b, points[i + 2]]
    boxes = _bounds(blocks)
    return _clear(local, boxes) and _alongs(local, [*boxes, *_bounds(containers)]) == 0
