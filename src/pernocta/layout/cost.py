"""The cost a layout minimises (ADR 0022 §5), in integers.

    cost = w₁·crossings + w₂·Σₑ f(lengthₑ / L) + w₃·bends + w₄·edges against the flow + w₅·area

with f(r) = (r − 1)² / r, which equals (length − L)² / (length · L): symmetric under r ↔ 1/r,
so half and double the target length cost the same.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence

from pernocta.layout.shapes import Point

TARGET_LENGTH = 12  # L, in grid units, tuned on fixtures
SCALE = 1000  # f is kept in thousandths, rounded down: exact and the same everywhere
W_CROSSING = 3000
W_LENGTH = 1
W_BEND = 200
W_AGAINST = 1500
W_AREA_PER = 40  # one unit of cost per this many square grid units
W_PUSH = 30  # per grid unit another box is pushed (ADR 0022 §6, rule 2)


def length_cost(length: int, target: int = TARGET_LENGTH) -> int:
    """f(length / target), in thousandths: 0 at the target, the same for half and double."""
    length = max(length, 1)
    return SCALE * (length - target) ** 2 // (length * target)


def manhattan(a: Point, b: Point) -> int:
    return abs(a.x - b.x) + abs(a.y - b.y)


def route_length(points: Sequence[Point]) -> int:
    return sum(manhattan(p, q) for p, q in itertools.pairwise(points))


def bends(points: Sequence[Point]) -> int:
    turns = 0
    for p, q, r in zip(points, points[1:], points[2:], strict=False):
        if (q.x - p.x) * (r.y - q.y) != (q.y - p.y) * (r.x - q.x):
            turns += 1
    return turns


def _side(p: Point, q: Point, r: Point) -> int:
    value = (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x)
    return (value > 0) - (value < 0)


def segments_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    """Whether two segments cross at a point inside both (not at their ends)."""
    return _side(a, b, c) * _side(a, b, d) < 0 and _side(c, d, a) * _side(c, d, b) < 0


def crossings(routes: Sequence[Sequence[Point]]) -> int:
    """Pairs of segments from different routes that cross."""
    segments = [(i, a, b) for i, points in enumerate(routes) for a, b in itertools.pairwise(points)]
    count = 0
    for x, (i, a, b) in enumerate(segments):
        for j, c, d in segments[x + 1 :]:
            if i != j and segments_cross(a, b, c, d):
                count += 1
    return count
