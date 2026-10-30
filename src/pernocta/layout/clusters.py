"""Arranging a cluster: boxes that overlap because they share descendants (ADR 0022 §4).

Two axis-parallel rectangles overlap exactly when their intervals overlap on both axes,
and one lies inside another exactly when its intervals lie inside the other's on both. So
an arrangement is an order of the boxes' edges along each axis. Every order of one axis
is enumerated and reduced to its signature (which pairs overlap, which lie inside which),
and pairs of signatures are checked. Up to `EXACT` boxes, every pair is, so the search is
exhaustive and a cluster it rejects can't be arranged; larger clusters, up to `LARGEST`,
are searched within a budget, and a cluster it rejects was only not arranged.

An arrangement must give:
- an overlap for every pair that shares a descendant, and disjoint boxes for every other
  pair (C2);
- a cell (the product of one slab between edges on each axis) covered by exactly the
  boxes of each sharing group, where what they share goes;
- a top-left cell for each box covered by it alone, where its label and its own
  contents go, so no box lies inside another, and no label is covered.

Sizes then follow exactly: each slab is as wide as the widest content placed in it.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from itertools import combinations

from pernocta.layout.shapes import Point, Rect

EXACT = 3  # clusters of up to this many boxes are searched exhaustively (measured)
LARGEST = 4  # larger clusters than EXACT, up to this, are searched within a budget
BUDGET = 20_000  # pairs of axis orders checked, for clusters larger than EXACT
MIN_SLAB = 2
PADDING = 1
HEADER = 3

type Order = tuple[tuple[int, int], ...]  # (box index, 0 for its start or 1 for its end)
# Which pairs overlap on an axis, and which (inner, outer) pairs lie inside one another.
type Signature = tuple[frozenset[frozenset[int]], frozenset[tuple[int, int]]]


@dataclass(frozen=True)
class Arranged:
    """An arrangement, or None; `complete` when the search covered every possibility, so
    that None means no arrangement exists."""

    arrangement: Arrangement | None
    complete: bool


@dataclass(frozen=True)
class Arrangement:
    rects: dict[str, Rect]  # each box, relative to the cluster's origin
    shared: dict[frozenset[str], Point]  # each sharing group → where its contents start
    own: dict[str, Point]  # each box → where its own contents start (inside its header)


def arrange(
    members: Sequence[str],
    groups: Sequence[frozenset[str]],
    own_sizes: Mapping[str, tuple[int, int]],
    group_sizes: Mapping[frozenset[str], tuple[int, int]],
    room: tuple[int, int, int] = (PADDING, HEADER, PADDING),
) -> Arranged:
    """An arrangement of `members` in which each of `groups` (sets of two or more members
    that share descendants) has a cell of its own: the one with the fewest overlaps no
    group asked for, ties by search order. Clusters above `LARGEST` aren't searched.
    `room` is how far a box's own contents keep from its sides, its top and its bottom,
    as the caller places them."""
    boxes = sorted(members)
    k = len(boxes)
    if k < 2 or k > LARGEST:
        return Arranged(None, complete=False)
    budget = None if k <= EXACT else BUDGET
    checks = 0
    complete = True
    index = {b: i for i, b in enumerate(boxes)}
    wanted = sorted({frozenset(index[m] for m in g) for g in groups}, key=sorted)
    overlapping = {frozenset(p) for g in wanted for p in combinations(sorted(g), 2)}
    # A pair that shares overlaps on both axes: only such axis orders are candidates.
    signatures = [(sig, o) for sig, o in _signatures(k) if overlapping <= sig[0]]
    by_overlaps: dict[frozenset[frozenset[int]], list[int]] = {}
    for n, (sig, _) in enumerate(signatures):
        by_overlaps.setdefault(sig[0], []).append(n)
    pairs = {frozenset(p) for p in combinations(range(k), 2)}
    found: tuple[int, int, int, Order, Order] | None = None
    for sx, (x_sig, x_order) in enumerate(signatures):
        # Pairs overlapping along x that must not overlap need to be apart along y.
        apart = (x_sig[0] & pairs) - overlapping
        for y_overlaps, members_y in by_overlaps.items():
            if y_overlaps & apart:
                continue
            for sy in members_y:
                y_sig, y_order = signatures[sy]
                checks += 1
                if budget is not None and checks > budget:
                    complete = False
                    break
                if not _pairs_fit(k, overlapping, x_sig, y_sig):
                    continue
                covers = _covers(k, x_order, y_order)
                if not _cells_fit(k, wanted, x_order, y_order, covers):
                    continue
                spurious = sum(
                    1
                    for cover in set(covers.values())
                    if len(cover) > 1 and cover not in set(wanted)
                )
                candidate = (spurious, sx, sy, x_order, y_order)
                if found is None or candidate[:3] < found[:3]:
                    found = candidate
        if found is not None and found[0] == 0:
            break  # nothing beats an arrangement with no spurious overlaps, found first
        if not complete:
            break
    if found is None:
        return Arranged(None, complete)
    _, _, _, x_order, y_order = found
    sized = _sized(boxes, wanted, x_order, y_order, own_sizes, group_sizes, room)
    return Arranged(sized, complete)


# ---- orders and their signatures


def _orders(k: int) -> Iterator[Order]:
    """Every order of k intervals' 2k ends, each start before its end."""

    def extend(
        prefix: list[tuple[int, int]], opened: set[int], closed: set[int]
    ) -> Iterator[Order]:
        if len(prefix) == 2 * k:
            yield tuple(prefix)
            return
        for i in range(k):
            if i not in opened:
                yield from extend([*prefix, (i, 0)], opened | {i}, closed)
            elif i not in closed:
                yield from extend([*prefix, (i, 1)], opened, closed | {i})

    yield from extend([], set(), set())


@cache
def _signatures(k: int) -> tuple[tuple[Signature, Order], ...]:
    """Each distinct (overlapping pairs, (inner, outer) containments) of an axis, with the
    first order that gives it."""
    seen: dict[Signature, Order] = {}
    for order in _orders(k):
        where = {end: n for n, end in enumerate(order)}
        start = {i: where[(i, 0)] for i in range(k)}
        end = {i: where[(i, 1)] for i in range(k)}
        overlaps = frozenset(
            frozenset({i, j})
            for i, j in combinations(range(k), 2)
            if start[i] < end[j] and start[j] < end[i]
        )
        inside = frozenset(
            (i, j)
            for i in range(k)
            for j in range(k)
            if i != j and start[j] < start[i] and end[i] < end[j]
        )
        seen.setdefault((overlaps, inside), order)
    return tuple(seen.items())


def _pairs_fit(
    k: int,
    overlapping: set[frozenset[int]],
    x_sig: Signature,
    y_sig: Signature,
) -> bool:
    for i, j in combinations(range(k), 2):
        pair = frozenset({i, j})
        both = pair in x_sig[0] and pair in y_sig[0]
        if both != (pair in overlapping):
            return False
    # No box inside another: each needs a cell of its own for its label.
    return not (x_sig[1] & y_sig[1])


def _covers(k: int, x_order: Order, y_order: Order) -> dict[tuple[int, int], frozenset[int]]:
    """Each cell (slab along x, slab along y) and the boxes covering it."""

    def spans(order: Order) -> dict[int, tuple[int, int]]:
        where = {end: n for n, end in enumerate(order)}
        return {i: (where[(i, 0)], where[(i, 1)]) for i in range(k)}

    xs, ys = spans(x_order), spans(y_order)
    cells: dict[tuple[int, int], frozenset[int]] = {}
    for sx in range(2 * k - 1):
        for sy in range(2 * k - 1):
            cover = frozenset(
                i for i in range(k) if xs[i][0] <= sx < xs[i][1] and ys[i][0] <= sy < ys[i][1]
            )
            cells[(sx, sy)] = cover
    return cells


def _cells_fit(
    k: int,
    wanted: Sequence[frozenset[int]],
    x_order: Order,
    y_order: Order,
    covers: Mapping[tuple[int, int], frozenset[int]],
) -> bool:
    present = set(covers.values())
    if any(group not in present for group in wanted):
        return False
    x_start = {i: x_order.index((i, 0)) for i in range(k)}
    y_start = {i: y_order.index((i, 0)) for i in range(k)}
    return all(covers[(x_start[i], y_start[i])] == frozenset({i}) for i in range(k))


# ---- sizes


def _sized(
    boxes: list[str],
    wanted: Sequence[frozenset[int]],
    x_order: Order,
    y_order: Order,
    own_sizes: Mapping[str, tuple[int, int]],
    group_sizes: Mapping[frozenset[str], tuple[int, int]],
    room: tuple[int, int, int] = (PADDING, HEADER, PADDING),
) -> Arrangement:
    side, top, bottom = room
    k = len(boxes)
    covers = _covers(k, x_order, y_order)
    widths = [MIN_SLAB] * (2 * k - 1)
    heights = [MIN_SLAB] * (2 * k - 1)
    x_start = {i: x_order.index((i, 0)) for i in range(k)}
    y_start = {i: y_order.index((i, 0)) for i in range(k)}
    for i, box in enumerate(boxes):
        width, height = own_sizes.get(box, (0, 0))
        sx, sy = x_start[i], y_start[i]
        widths[sx] = max(widths[sx], width + 2 * side)
        heights[sy] = max(heights[sy], top + height + bottom)
    placed: dict[frozenset[int], tuple[int, int]] = {}
    for group in wanted:
        cell = min(c for c, cover in covers.items() if cover == group)
        placed[group] = cell
        named = frozenset(boxes[i] for i in group)
        width, height = group_sizes.get(named, (0, 0))
        widths[cell[0]] = max(widths[cell[0]], width + 2 * PADDING)
        heights[cell[1]] = max(heights[cell[1]], height + 2 * PADDING)
    x_at = [sum(widths[:s]) for s in range(2 * k)]
    y_at = [sum(heights[:s]) for s in range(2 * k)]
    rects: dict[str, Rect] = {}
    own: dict[str, Point] = {}
    for i, box in enumerate(boxes):
        x0, x1 = x_at[x_order.index((i, 0))], x_at[x_order.index((i, 1))]
        y0, y1 = y_at[y_order.index((i, 0))], y_at[y_order.index((i, 1))]
        rects[box] = Rect(x0, y0, x1 - x0, y1 - y0)
        own[box] = Point(x0 + side, y0 + top)
    shared = {
        frozenset(boxes[i] for i in group): Point(x_at[cell[0]] + PADDING, y_at[cell[1]] + PADDING)
        for group, cell in placed.items()
    }
    return Arrangement(rects, shared, own)
