"""Placing one box among fixed ones, and pushing (ADR 0022 §6, rules 2, 4 and 5).

Within one container: rectangles relative to its inside, in grid units.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from pernocta.layout import cost
from pernocta.layout.shapes import Point, Rect, around

GAP = 2
RADIUS = 16  # how far from its best spot a new box looks, in grid units
STEP = 2


@dataclass
class Pushed:
    rects: dict[str, Rect]
    moved: dict[str, tuple[int, int]] = field(default_factory=dict[str, tuple[int, int]])

    @property
    def distance(self) -> int:
        return sum(abs(dx) + abs(dy) for dx, dy in self.moved.values())


def push(
    rects: Mapping[str, Rect],
    movers: Sequence[str],
    may_overlap: Callable[[str, str], bool] = lambda a, b: False,
    together: Callable[[str], Sequence[str]] = lambda key: (key,),
) -> Pushed:
    """Moves what the `movers` land on by the smallest translation that clears it, to the
    right or downward, and what that lands on in turn. Boxes that may overlap (a cluster's
    members) don't push each other; boxes that move together (a cluster) move as one."""
    result = Pushed(dict(rects))
    current = result.rects
    fixed = set(movers)
    queue = list(movers)
    steps = 0
    limit = 4 * len(current) ** 2 + 16
    while queue and steps < limit:
        steps += 1
        mover = queue.pop(0)
        group = set(together(mover))
        for other in sorted(current, key=lambda k: (current[k].y, current[k].x, k)):
            if other in group or other in fixed or may_overlap(mover, other):
                continue
            a, b = current[mover], current[other]
            if not a.grown(GAP // 2).overlaps(b.grown(GAP // 2)):
                continue
            dx, dy = a.right + GAP - b.x, a.bottom + GAP - b.y
            shift = (dx, 0) if dx <= dy else (0, dy)
            for member in together(other):
                current[member] = current[member].moved(*shift)
                was = result.moved.get(member, (0, 0))
                result.moved[member] = (was[0] + shift[0], was[1] + shift[1])
                if member not in queue:
                    queue.append(member)
    return result


def place(
    rects: Mapping[str, Rect],
    size: tuple[int, int],
    neighbours: Sequence[Point] = (),
    may_overlap: Callable[[str], bool] = lambda other: False,
    together: Callable[[str], Sequence[str]] = lambda key: (key,),
    key: str = "\x02new",
) -> tuple[Point, Pushed]:
    """Where a new box goes among fixed ones: near the barycentre of the boxes it is
    connected to (`neighbours`, their centres), or else beside the existing content, at
    the lowest cost, counting what it would push. Ties go to the higher row, then the
    column further left."""
    width, height = size
    if neighbours:
        n = len(neighbours)
        # Clamped into the container: neighbours elsewhere may lie far above or left of it.
        target = Point(
            max(0, sum(p.x for p in neighbours) // n - width // 2),
            max(0, sum(p.y for p in neighbours) // n - height // 2),
        )
    elif rects:
        target = Point(around(list(rects.values())).right + GAP, 0)
    else:
        target = Point(0, 0)
    content = around(list(rects.values())) if rects else None
    offsets = sorted(
        (
            (dx, dy)
            for dy in range(-RADIUS, RADIUS + 1, STEP)
            for dx in range(-RADIUS, RADIUS + 1, STEP)
        ),
        key=lambda o: (abs(o[0]) + abs(o[1]), o[1], o[0]),
    )
    best: tuple[int, int, int, Point, Pushed] | None = None
    for dx, dy in offsets:
        at = Point(target.x + dx, target.y + dy)
        if at.x < 0 or at.y < 0:
            continue
        mine = Rect(at.x, at.y, width, height)
        centre = mine.centre
        base = sum(cost.W_LENGTH * cost.length_cost(cost.manhattan(centre, p)) for p in neighbours)
        box = mine if content is None else around([content, mine])
        bound = base + box.width * box.height // cost.W_AREA_PER
        # Each box it lands on must move at least its smallest clearing shift: together, a
        # lower bound on what pushing costs.
        shifts = [
            min(mine.right + GAP - r.x, mine.bottom + GAP - r.y)
            for other, r in rects.items()
            if not may_overlap(other) and mine.grown(GAP // 2).overlaps(r.grown(GAP // 2))
        ]
        blocked = bool(shifts)
        bound += cost.W_PUSH * sum(shifts)
        if best is not None and (bound, at.y, at.x) >= best[:3]:
            continue
        if not blocked:
            candidate = (bound, at.y, at.x, at, Pushed(dict(rects)))
        else:
            trial = {**rects, key: mine}
            pushed = push(
                trial,
                [key],
                may_overlap=lambda a, b: may_overlap(b if a == key else a),
                together=together,
            )
            moved = around(list(pushed.rects.values()))
            total = base + cost.W_PUSH * pushed.distance
            total += moved.width * moved.height // cost.W_AREA_PER
            candidate = (total, at.y, at.x, at, pushed)
        if best is None or candidate[:3] < best[:3]:
            best = candidate
    assert best is not None
    _, _, _, at, pushed = best
    pushed.rects.pop(key, None)
    return at, pushed
