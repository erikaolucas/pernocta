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
from fractions import Fraction

from pernocta.layout import clusters as arranging
from pernocta.layout import level as levels
from pernocta.layout import place as placing
from pernocta.layout.route import (
    MARGIN,
    nudged,
    own_cost,
    pair_cost,
    segments,
    shaped,
    simplified,
)
from pernocta.layout.route import cost as route_cost
from pernocta.layout.shapes import Point, Rect, around
from pernocta.model.model import Model
from pernocta.model.records import Box
from pernocta.views.structure import End, Structure
from pernocta.views.text import label_width

# Grid units (8 pixels at 100%, ADR 0022 §1).
HEADER = 3  # the label's band, the icon in its upper right corner
PADDING = 1
INSET = 3  # a container's room inside, left and right: for edges crossing its border
ROOM = 2  # and above and below its children: for routes around them, inside it
DOTTED = 2  # the dotted run next to an end node (ADR 0021 §4)
PORT_GAP = 2
MIN_WIDTH = 10
MIN_HEIGHT = 5
ICON = 2
GAP = 2
STUB = 6  # how far a dotted end reaches beyond what is drawn

__all__ = ["Geometry", "Point", "Rect", "arrange", "label_width"]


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
            max(leaf[0], INSET + right + INSET),
            max(leaf[1], HEADER + ROOM + bottom + ROOM),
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
            found = arranging.arrange(
                sorted(cluster), groups, own, group_sizes, (INSET, HEADER + ROOM, ROOM)
            )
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
        return _straightened(rects, [e for e in edges if not set(e) & set(blocks)])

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
            self._place(frozenset({box}), Point(rect.x + INSET, rect.y + HEADER + ROOM))
        for key in sorted(k for k in self.children if len(k) > 1 and k not in self.g.origins):
            rects = [self.g.rects[e] for e in sorted(key) if e in self.g.rects]
            region = rects[0] if rects else None
            for other in rects[1:]:
                region = region.intersection(other) if region else None
            if region is not None:
                self._place(key, Point(region.x + PADDING, region.y + PADDING))

    # ---- ports and routes

    def _end_rect(self, end: End) -> Rect | None:
        """The box an end is on: its port's owner, or its place; None outside."""
        if end.place is None:
            return None
        if end.port is not None and end.port in self.model.ports:
            owner = self.model.ports[end.port].element
            if owner in self.g.rects:
                return self.g.rects[owner]
        return self._place_rect(end.place)

    def _ports(self) -> None:
        """Each end's side and point, before routing (ADR 0022 §7, revised in 4b.1). An
        end faces where its connection leads (`_facing`), and a port takes the side most of
        its connections face. Along a side, ends are ordered by where they lead; an end
        whose box shares some height (or width) with its peer's aims at the middle of what
        they share, so the connection can run straight, and the others are spread evenly.
        Routing then refines this (`_refine`)."""
        self.att: dict[object, _Attachment] = {}
        self.edge_ends: list[tuple[object | None, object | None]] = []
        self.slot_cache: dict[tuple[object, str], list[int]] = {}
        for index, edge in enumerate(self.s.edges):
            keys: list[object | None] = []
            for here, there, source in (
                (edge.source, edge.target, True),
                (edge.target, edge.source, False),
            ):
                rect = self._end_rect(here)
                if rect is None:
                    keys.append(None)
                    continue
                key = self._attachment(here, index, source)
                keys.append(key)
                if key not in self.att:
                    if isinstance(key, str):
                        direction = self.model.ports[key].direction
                        conventional = "left" if direction == "consumes" else "right"
                        owners = {self.model.ports[key].element}
                    else:
                        conventional = "right" if source else "left"
                        owners = set(here.place or ())
                    self.att[key] = _Attachment(rect, owners, conventional, index)
                peer = self._end_rect(there)
                self.att[key].peers.append((peer, source))
            self.edge_ends.append((keys[0], keys[1]))
        for box, ports in self.s.ports.items():  # ports without drawn connections
            rect = self.g.rects.get(box)
            for port in ports if rect is not None else ():
                if port not in self.att:
                    direction = self.model.ports[port].direction
                    side = "left" if direction == "consumes" else "right"
                    self.att[port] = _Attachment(rect, {box}, side, len(self.s.edges))  # type: ignore[arg-type]
        for attachment in self.att.values():
            sides = [_facing(attachment.rect, peer, source) for peer, source in attachment.peers]
            sides = sides or [attachment.conventional]
            tally = {s: sides.count(s) for s in sides}
            most = max(tally.values())
            tied = [s for s in SIDE_ORDER if tally.get(s) == most]
            attachment.side = (
                attachment.conventional if attachment.conventional in tied else tied[0]
            )
        groups: dict[tuple[Rect, str], list[object]] = {}
        for key, attachment in self.att.items():
            groups.setdefault((attachment.rect, attachment.side), []).append(key)
        for (rect, side), keys in sorted(groups.items(), key=lambda kv: (repr(kv[0]), kv[0][1])):
            self._assign(rect, side, keys)
        self._publish()

    def _aim(self, key: object, side: str) -> tuple[Fraction, bool]:
        """Where along `side` an end wants to sit, and whether that lines it up with its
        peer (strongly), from the peers on that side."""
        attachment = self.att[key]
        rect = attachment.rect
        found: list[tuple[Fraction, bool]] = []
        for peer, source in attachment.peers:
            if peer is None or _facing(rect, peer, source) != side:
                continue
            if side in ("left", "right"):
                low = max(rect.y, peer.y) + HEADER + 1
                high = min(rect.bottom, peer.bottom) - 1
                if low <= high:
                    found.append((Fraction(low + high, 2), True))
                else:
                    found.append((Fraction(2 * peer.y + peer.height, 2), False))
            else:
                low, high = max(rect.x, peer.x) + 1, min(rect.right, peer.right) - 1
                if low <= high:
                    found.append((Fraction(low + high, 2), True))
                else:
                    found.append((Fraction(2 * peer.x + peer.width, 2), False))
        if not found:
            return Fraction(10**9), False  # outside, or leading nowhere: last
        strong = [a for a, s in found if s]
        chosen = strong or [a for a, _ in found]
        return Fraction(sum(chosen), len(chosen)), bool(strong)

    def _slots(self, key: object, side: str) -> list[int]:
        """The rows (left and right) or columns (top and bottom) an end may take on a side
        of its box: below the label band, off the corners, and clear of other boxes."""
        cached = self.slot_cache.get((key, side))
        if cached is None:
            cached = self.slot_cache[(key, side)] = self._find_slots(key, side)
        return cached

    def _find_slots(self, key: object, side: str) -> list[int]:
        attachment = self.att[key]
        rect = attachment.rect
        free = self._uncovered(attachment.owners)
        if side in ("left", "right"):
            x = rect.x if side == "left" else rect.right
            every = list(range(rect.y + HEADER + 1, rect.bottom))
            clear = [y for y in every if free(Point(x, y))]
        else:
            y = rect.y if side == "top" else rect.bottom
            every = list(range(rect.x + 1, rect.right))
            clear = [x for x in every if free(Point(x, y))]
        return clear or every

    def _assign(self, rect: Rect, side: str, keys: list[object]) -> None:
        """Points for the ends on one side of a box: in order of where they lead, each at
        its aim when it lines up with its peer, else spread evenly, a unit apart at least."""
        aims = {k: self._aim(k, side) for k in keys}
        ordered = sorted(keys, key=lambda k: (aims[k][0], self.att[k].first, repr(k)))
        slots = self._slots(ordered[0], side)
        n = len(ordered)
        spread = [
            slots[min(len(slots) - 1, ((2 * i + 2) * len(slots)) // (2 * n + 2))] for i in range(n)
        ]
        positions: list[int] = []
        for i, key in enumerate(ordered):
            aim, strong = aims[key]
            want = round(aim) if strong else spread[i]
            low = positions[-1] + 1 if positions else slots[0]
            later = [v for v in slots if v >= low] or [slots[-1]]
            positions.append(min(later, key=lambda v, want=want: (abs(v - want), v)))
        for key, position in zip(ordered, positions, strict=True):
            self._put(key, side, position)

    def _put(self, key: object, side: str, position: int) -> None:
        attachment = self.att[key]
        rect = attachment.rect
        attachment.side = side
        if side == "left":
            attachment.point = Point(rect.x, position)
        elif side == "right":
            attachment.point = Point(rect.right, position)
        elif side == "top":
            attachment.point = Point(position, rect.y)
        else:
            attachment.point = Point(position, rect.bottom)

    def _publish(self) -> None:
        self.place_points: dict[tuple[int, bool], tuple[Point, str]] = {}
        for key, attachment in self.att.items():
            found = (attachment.point, attachment.side)
            if isinstance(key, str):
                self.g.ports[key] = found
            else:
                index, source = key  # type: ignore[misc]
                self.place_points[(index, source)] = found

    def _uncovered(self, owners: set[str]) -> Callable[[Point], bool]:
        """Whether a point on the box of `owners` is clear of every other box: not inside
        one, nor on its border. The box's own ancestors don't count."""
        mine = owners | {a for o in owners for a in self.model.ancestors(o)}
        others = [r for b, r in self.g.rects.items() if b not in mine]

        def free(point: Point) -> bool:
            return not any(r.x <= point.x <= r.right and r.y <= point.y <= r.bottom for r in others)

        return free

    def _attachment(self, end: End, index: int, source: bool) -> object:
        """What an end is attached to: its port, when the port's owner is drawn, or else
        this end of this edge, at a place."""
        port = end.port
        drawn = port is not None and port in self.model.ports
        if drawn and self.model.ports[port].element in self.g.rects:  # type: ignore[index]
            return port
        return (index, source)

    def _place_rect(self, place: frozenset[str]) -> Rect | None:
        rects = [self.g.rects[p] for p in sorted(place) if p in self.g.rects]
        if not rects:
            return None
        region: Rect | None = rects[0]
        for other in rects[1:]:
            region = region.intersection(other) if region else None
        return region or rects[0]

    def _point(self, end: End, outgoing: bool, index: int) -> tuple[Point, str] | None:
        key = self.edge_ends[index][0 if outgoing else 1]
        if end.place is None or key is None:
            return None
        attachment = self.att[key]
        return attachment.point, attachment.side

    def _ancestors(self, *ends: End) -> list[set[str]]:
        found: list[set[str]] = []
        for end in ends:
            if end.port is not None and end.port in self.model.ports:
                found.append(set(self.model.ancestors(self.model.ports[end.port].element)))
            elif end.place is not None:
                found.append({a for e in end.place for a in self.model.ancestors(e)})
        return found

    def _containers(self, *ends: End) -> list[Rect]:
        """The drawn boxes a route may run inside: its ends' ancestors."""
        around = set[str]().union(*self._ancestors(*ends))
        return [r for b, r in sorted(self.g.rects.items()) if b in around]

    def _obstacles(self, *ends: End) -> list[Rect]:
        """Every box but the ends' ancestors: a route may run inside a parent it starts in,
        never through another box, nor through or along its own ends' boxes (it leaves
        and enters them across the side its port is on). The labels of the boxes it runs
        inside are obstacles too: it may cross their label bands elsewhere, to leave."""
        clear = set[str]().union(*self._ancestors(*ends))
        found = [r for b, r in sorted(self.g.rects.items()) if b not in clear]
        found += [
            Rect(r.x, r.y, min(r.width, PADDING + label_width(self.label(b)) + 1), HEADER)
            for b, r in sorted(self.g.rects.items())
            if b in clear
        ]
        return found

    def _bound(self, *ends: End) -> Rect | None:
        """The innermost drawn box both ends are inside, which the route never leaves."""
        sets = self._ancestors(*ends)
        if len(sets) < 2:
            return None
        common = sets[0] & sets[1]
        inside = [self.g.rects[b] for b in sorted(common) if b in self.g.rects]
        return min(inside, key=lambda r: (r.width * r.height, r.x, r.y), default=None)

    def _edges(self) -> None:
        drawn = list(self.g.rects.values())
        frame = self.g.rects.get(self.s.frame) if self.s.frame else None
        # What routes to the outside leave: the frame, or around everything drawn.
        self.boundary = frame or (around(drawn).grown(GAP) if drawn else Rect(0, 0, 1, 1))
        self.contexts: list[_Context] = []
        routes: list[list[Point]] = []
        nodes: list[Point | None] = []
        used: set[Point] = set()
        for index, edge in enumerate(self.s.edges):
            obstacles = self._obstacles(edge.source, edge.target)
            inside = self._containers(edge.source, edge.target)
            if frame is not None and frame not in inside:
                inside.append(frame)  # an edge leaving the frame crosses it, never runs along it
            source, target = self.edge_ends[index]
            if source is not None and target is not None:
                bound = self._bound(edge.source, edge.target)
                obstacles += _walls(bound) if bound is not None else []
            else:
                obstacles += _walls(self.boundary)
            context = _Context(obstacles, inside, source is not None and target is not None)
            self.contexts.append(context)
            found = self._route(index, routes, used)
            assert found is not None
            points, node = found
            if node is not None:
                used.add(node)
            routes.append(points)
            nodes.append(node)
        self._refine(routes, nodes)
        self._publish()
        insides = [c.inside for c in self.contexts]
        routes = nudged(routes, [c.obstacles for c in self.contexts], insides)
        for index, (points, node) in enumerate(zip(routes, nodes, strict=True)):
            span: tuple[int, int] | None = None
            if node is not None:
                # Solid, but for a short run at the end node: the mark of a connection to
                # something the view doesn't draw (ADR 0021 §4, as revised in 4b.1).
                outward = self.edge_ends[index][0] is not None
                points, at = _split_near_end(points, at_end=outward)
                span = (at, len(points) - 1) if outward else (0, at)
            self.g.routes.append((points, span))
            self.g.end_nodes.append(node)

    def _route(
        self, index: int, routed: list[list[Point]], used: set[Point], search: bool = True
    ) -> tuple[list[Point], Point | None] | None:
        """Edge `index`'s route, among `routed`, and its end node if it leads outside; None
        if, without `search`, no simple shape is free."""
        context = self.contexts[index]
        source, target = self.edge_ends[index]
        if context.inner:
            assert source is not None and target is not None
            a, b = self.att[source], self.att[target]
            found = shaped(
                a.point, a.side, b.point, b.side, context.obstacles, routed, context.inside, search
            )
            return None if found is None else (found, None)
        key = source if source is not None else target
        assert key is not None
        attachment = self.att[key]
        return self._exit(
            (attachment.point, attachment.side),
            source is not None,
            self.boundary,
            context.obstacles,
            routed,
            context.inside,
            used,
            search,
        )

    # ---- refining (project owner's review, 4b.1): rules a search tries after routing

    def _refine(self, routes: list[list[Point]], nodes: list[Point | None]) -> None:
        """Improves the routes by moving ends, one change at a time, keeping a change only
        if the total cost (`own_cost` of each route, `pair_cost` of each pair) falls:
        swapping two neighbouring ends on a side, moving an end along its side, and moving
        it to another side its connections could face. Only ends of routes that cross,
        touch, run along a border or bend twice or more are tried, within a budget of
        `REFINE_BUDGET` changes, in a fixed order."""
        n = len(routes)
        if n == 0:
            return
        borders = [[*c.obstacles, *c.inside] for c in self.contexts]
        own = [own_cost(routes[i], borders[i]) for i in range(n)]
        boxes = [_extent(r) for r in routes]

        def priced(a: list[Point], box_a: Rect, b: list[Point], box_b: Rect) -> int:
            """`pair_cost`, skipped for routes whose extents don't meet."""
            if box_a.x > box_b.right or box_b.x > box_a.right:
                return 0
            if box_a.y > box_b.bottom or box_b.y > box_a.bottom:
                return 0
            return pair_cost(a, b)

        pairs: dict[tuple[int, int], int] = {
            (i, j): priced(routes[i], boxes[i], routes[j], boxes[j])
            for i in range(n)
            for j in range(i + 1, n)
        }
        by_key: dict[object, list[int]] = {}
        for index, (source, target) in enumerate(self.edge_ends):
            for key in (source, target):
                if key is not None:
                    by_key.setdefault(key, []).append(index)

        def pair(i: int, j: int) -> int:
            return pairs[(i, j) if i < j else (j, i)]

        def troubled() -> list[object]:
            bad = {
                i
                for i in range(n)
                if len(routes[i]) >= 4
                or own[i] > _length_only(routes[i]) + 2 * BEND_COST
                or any(pair(i, j) for j in range(n) if j != i)
            }
            keys = {k for i in bad for k in self.edge_ends[i] if k is not None}
            return sorted(keys, key=repr)

        budget = REFINE_BUDGET
        improved = True
        while improved and budget > 0:
            improved = False
            for key in troubled():
                for move in self._moves(key):
                    if budget == 0:
                        break
                    budget -= 1
                    saved = {k: (self.att[k].side, self.att[k].point) for k in move}
                    for k, (side, position) in move.items():
                        self._put(k, side, position)
                    affected = sorted({i for k in move for i in by_key.get(k, [])})
                    before = sum(own[i] for i in affected) + sum(
                        pair(i, j)
                        for i in affected
                        for j in range(n)
                        if j != i and (j not in affected or i < j)
                    )
                    trial = list(routes)
                    trial_nodes = list(nodes)
                    shapeless = False
                    for i in affected:
                        others = [r for j, r in enumerate(trial) if j != i]
                        used = {p for j, p in enumerate(trial_nodes) if p is not None and j != i}
                        # Simple shapes only: a change that needs the grid search is
                        # rarely better, and costs more to try than it is worth.
                        found = self._route(i, others, used, search=False)
                        if found is None:
                            shapeless = True
                            break
                        trial[i], trial_nodes[i] = found
                    if shapeless:
                        for k, (side, point) in saved.items():
                            self.att[k].side, self.att[k].point = side, point
                        continue
                    trial_own = {i: own_cost(trial[i], borders[i]) for i in affected}
                    trial_boxes = {i: _extent(trial[i]) for i in affected}

                    extents = [trial_boxes.get(j, boxes[j]) for j in range(n)]
                    trial_pairs = {
                        (min(i, j), max(i, j)): priced(
                            trial[min(i, j)],
                            extents[min(i, j)],
                            trial[max(i, j)],
                            extents[max(i, j)],
                        )
                        for i in affected
                        for j in range(n)
                        if j != i
                    }
                    after = sum(trial_own.values()) + sum(
                        trial_pairs[(min(i, j), max(i, j))]
                        for i in affected
                        for j in range(n)
                        if j != i and (j not in affected or i < j)
                    )
                    if after < before:
                        for i in affected:
                            routes[i], nodes[i], own[i] = trial[i], trial_nodes[i], trial_own[i]
                            boxes[i] = trial_boxes[i]
                        pairs.update(trial_pairs)
                        improved = True
                        break
                    for k, (side, point) in saved.items():
                        self.att[k].side, self.att[k].point = side, point
                if improved:
                    break

    def _moves(self, key: object) -> list[dict[object, tuple[str, int]]]:
        """The changes tried for an end, each as the ends it moves and where: a swap with
        each neighbour on its side, the nearest free places along its side, and the
        nearest free place on each other side its connections face."""
        attachment = self.att[key]
        side = attachment.side
        here = _position(attachment)
        neighbours = sorted(
            (
                k
                for k, a in self.att.items()
                if a.rect == attachment.rect and a.side == side and k != key
            ),
            key=lambda k: _position(self.att[k]),
        )
        taken = {_position(self.att[k]) for k in neighbours}
        moves: list[dict[object, tuple[str, int]]] = []
        before = [k for k in neighbours if _position(self.att[k]) < here]
        after = [k for k in neighbours if _position(self.att[k]) > here]
        for other in ([before[-1]] if before else []) + ([after[0]] if after else []):
            moves.append({key: (side, _position(self.att[other])), other: (side, here)})
        free = [v for v in self._slots(key, side) if v not in taken and v != here]
        for v in sorted(free, key=lambda v: (abs(v - here), v))[:REFINE_SLOTS]:
            moves.append({key: (side, v)})
        for other_side in self._facings(key):
            if other_side == side:
                continue
            occupied = {
                _position(a)
                for a in self.att.values()
                if a.rect == attachment.rect and a.side == other_side
            }
            slots = [v for v in self._slots(key, other_side) if v not in occupied]
            if slots:
                aim, _ = self._aim(key, other_side)
                target = round(aim) if aim < 10**8 else slots[len(slots) // 2]
                moves.append({key: (other_side, min(slots, key=lambda v: (abs(v - target), v)))})
        return moves

    def _facings(self, key: object) -> list[str]:
        """The sides an end could face: toward each peer, along either axis it is apart
        on, or its usual side."""
        attachment = self.att[key]
        rect = attachment.rect
        found: set[str] = {attachment.conventional}
        for peer, source in attachment.peers:
            if peer is None or rect.overlaps(peer) or rect.contains(peer) or peer.contains(rect):
                found.add("right" if source else "left")
                continue
            if peer.x >= rect.right:
                found.add("right")
            if peer.right <= rect.x:
                found.add("left")
            if peer.y >= rect.bottom:
                found.add("bottom")
            if peer.bottom <= rect.y:
                found.add("top")
        return [s for s in SIDE_ORDER if s in found]

    def _exit(
        self,
        anchored: tuple[Point, str],
        outward: bool,
        boundary: Rect,
        obstacles: list[Rect],
        routes: list[list[Point]],
        inside: list[Rect],
        used: set[Point],
        search: bool = True,
    ) -> tuple[list[Point], Point] | None:
        """A route to the outside: inside the boundary to a point on its side (the left
        for what comes in, the right for what goes out), then straight out to the end
        node, so that it never bends outside. Of the heights it could leave at, the one
        whose route costs least."""
        point, side = anchored
        x = boundary.right if outward else boundary.x
        node_x = x + STUB if outward else x - STUB
        top = boundary.y + (HEADER if boundary == self.g.rects.get(self.s.frame or "") else 0)
        low, high = top + 1, boundary.bottom - 1
        heights = {point.y, low, high}
        heights |= {v for r in obstacles for v in (r.y - MARGIN, r.bottom + MARGIN)}
        candidates = sorted(
            (y for y in heights if low <= y <= high and Point(node_x, y) not in used),
            key=lambda y: (abs(y - point.y), y),
        )[:8] or [point.y]
        best: tuple[int, list[Point], Point] | None = None
        # Simple shapes at every height first; the grid search, at the port's, only if
        # none is free.
        drawn = segments(routes, point)  # once, for every height tried
        tries = [(y, False) for y in candidates]
        if search:
            tries.append((candidates[0], True))
        for y, searching in tries:
            if searching and best is not None:
                break
            gate = Point(x, y)
            if outward:
                inner = shaped(
                    point, side, gate, "left", obstacles, routes, inside, searching, drawn
                )
            else:
                inner = shaped(
                    gate, "right", point, side, obstacles, routes, inside, searching, drawn
                )
            if inner is None:
                continue
            path = simplified([*inner, Point(node_x, y)] if outward else [Point(node_x, y), *inner])
            found = route_cost(inner, obstacles, routes, inside)
            if best is None or found < best[0]:
                best = (found, path, Point(node_x, y))
        if best is None:
            return None
        return best[1], best[2]


SIDE_ORDER = ("left", "right", "top", "bottom")
REFINE_BUDGET = 24  # changes the refining search tries, per scene (measured: more rarely helps)
REFINE_SLOTS = 3  # nearest free places along its side tried for an end
BEND_COST = 6  # as the router prices a bend


@dataclass
class _Attachment:
    """A port, or one end of an edge at a place: its box, the elements it belongs to, its
    usual side, the first edge it is on, its peers (each peer's box or None outside, and
    whether this end is the source), and its side and point."""

    rect: Rect
    owners: set[str]
    conventional: str
    first: int
    peers: list[tuple[Rect | None, bool]] = field(default_factory=list[tuple[Rect | None, bool]])
    side: str = ""
    point: Point = field(default_factory=lambda: Point(0, 0))


@dataclass(frozen=True)
class _Context:
    """What an edge's route must avoid, may run inside, and whether both ends are drawn."""

    obstacles: list[Rect]
    inside: list[Rect]
    inner: bool


def _position(attachment: _Attachment) -> int:
    """Where an end sits along its side."""
    return attachment.point.y if attachment.side in ("left", "right") else attachment.point.x


STRAIGHTEN = 4  # how far the layout moves a box, up or down, to line up a connection


def _straightened(rects: dict[str, Rect], edges: list[tuple[str, str]]) -> dict[str, Rect]:
    """A level's boxes with connections between side-by-side boxes lined up where a small
    move allows (project owner's review, 4b.1): the box with fewer connections moves up
    or down, by `STRAIGHTEN` at most, so that the two boxes' port rows (below their label
    bands) overlap and the connection can run straight; never onto another box, and each
    box moves once at most."""
    result = dict(rects)
    degree: dict[str, int] = {}
    for a, b in edges:
        degree[a] = degree.get(a, 0) + 1
        degree[b] = degree.get(b, 0) + 1
    moved: set[str] = set()
    for a, b in edges:
        if a not in result or b not in result:
            continue
        ra, rb = result[a], result[b]
        if ra.x < rb.right and rb.x < ra.right:
            continue  # one above the other: their ports face up and down
        shared = min(ra.bottom, rb.bottom) - 1 - (max(ra.y, rb.y) + HEADER + 1)
        if shared >= 0:
            continue  # their port rows overlap already
        for box, other in sorted(((a, b), (b, a)), key=lambda p: (degree[p[0]], p[0])):
            if box in moved:
                continue
            here, there = result[box], result[other]
            shift = there.y - here.y  # tops level: the port rows overlap fully
            if abs(shift) > STRAIGHTEN or here.y + shift < 0:
                continue
            candidate = here.moved(0, shift)
            if any(
                key != box and candidate.grown(GAP // 2).overlaps(r.grown(GAP // 2))
                for key, r in result.items()
            ):
                continue
            result[box] = candidate
            moved.add(box)
            break
    return result


def _extent(points: list[Point]) -> Rect:
    """The rectangle around a route."""
    xs, ys = [p.x for p in points], [p.y for p in points]
    return Rect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def _length_only(points: list[Point]) -> int:
    return sum(abs(b.x - a.x) + abs(b.y - a.y) for a, b in itertools.pairwise(points))


def _facing(rect: Rect, peer: Rect | None, source: bool) -> str:
    """The side of `rect` facing `peer`; by direction when there is no peer (outside the
    view: in from the left, out to the right) or the two overlap."""
    if peer is None or rect.overlaps(peer) or rect.contains(peer) or peer.contains(rect):
        return "right" if source else "left"
    if rect.x < peer.right and peer.x < rect.right:  # sharing width: one above the other
        return "bottom" if peer.y >= rect.bottom else "top"
    return "right" if peer.x >= rect.right else "left"


def _walls(bound: Rect) -> list[Rect]:
    """Four boxes around `bound`, so that a route stays inside it."""
    w = 2  # closed all round, so thin walls hold as well as thick ones
    return [
        Rect(bound.x - w, bound.y - w, w, bound.height + 2 * w),
        Rect(bound.right, bound.y - w, w, bound.height + 2 * w),
        Rect(bound.x, bound.y - w, bound.width, w),
        Rect(bound.x, bound.bottom, bound.width, w),
    ]


def _split_near_end(points: list[Point], at_end: bool) -> tuple[list[Point], int]:
    """The route with a point `DOTTED` units from its end (or its start), and that
    point's index; the whole route if it is shorter."""
    ordered = points if at_end else list(reversed(points))
    left = DOTTED
    for i in range(len(ordered) - 1, 0, -1):
        a, b = ordered[i - 1], ordered[i]
        length = abs(b.x - a.x) + abs(b.y - a.y)
        if length >= left:
            step = Point((a.x > b.x) - (a.x < b.x), (a.y > b.y) - (a.y < b.y))
            cut = Point(b.x + step.x * left, b.y + step.y * left)
            split = [*ordered[:i], cut, *ordered[i:]] if cut != a else list(ordered)
            at = i if cut != a else i - 1
            if at_end:
                return split, at
            return list(reversed(split)), len(split) - 1 - at
        left -= length
    return points, 0 if at_end else len(points) - 1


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
