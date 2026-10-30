"""Scenes (ADR 0021 §7): a view computed into positioned shapes, the one thing a frontend
draws. The same model, view, mode and revealed elements give the same scene, byte for
byte (P7)."""

from __future__ import annotations

import itertools
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from pernocta.model.model import Model
from pernocta.model.records import View
from pernocta.store.problems import Finding
from pernocta.views import geometry as sizes
from pernocta.views import text
from pernocta.views.geometry import Geometry, Point, Rect, arrange
from pernocta.views.structure import Mode, Structure, structure

type Json = dict[str, Any]

TARGET_LENGTH = 12  # L, in grid units (ADR 0022 §5), until 3f tunes it
# How boxes are drawn, for frontends: pixels per grid unit, the label's font and size in
# pixels, and in grid units the label's band, the padding and the icon's size.
STYLE: Json = {
    "grid": text.GRID,
    "font": text.FONT,
    "label_size": text.LABEL_SIZE,
    "header": sizes.HEADER,
    "padding": sizes.PADDING,
    "icon": sizes.ICON,
}


@dataclass(frozen=True)
class Scene:
    view: str
    mode: Mode
    structure: Structure
    geometry: Geometry
    json: Json  # everything a frontend draws (ADR 0021 §7)

    def relative(self, element: str) -> Rect | None:
        """Where an element's box is, relative to its container: what a view stores."""
        return self.geometry.relative.get(element)


def build_scene(
    model: Model,
    view: View,
    mode: Mode | None = None,
    reveal: Iterable[str] = (),
    findings: Sequence[Finding] = (),
    icon: Callable[[str], str | None] = lambda kind: None,
    revision: int | None = None,
    fresh: frozenset[str] = frozenset(),
    forced: Mapping[str, Point] | None = None,
) -> Scene:
    revealed = frozenset(e for e in reveal if e in model.elements)
    if revealed:
        # Revealing expands the ancestors of these elements, in this scene only (ADR 0021 §6).
        around = {a for e in revealed for a in model.ancestors(e)}
        view = replace(view, elements=view.elements | revealed, expanded=view.expanded | around)
    shape = structure(model, view, mode)
    geometry = arrange(model, shape, fresh=fresh, forced=forced)
    on_record = Counter[tuple[str, str]](
        (f.location.record or "", str(f.severity)) for f in findings if f.location.record
    )
    boxes: list[Json] = []
    for key in sorted(geometry.rects, key=lambda k: (_depth(shape, geometry, k), k)):
        element = model.elements[key]
        kinds = sorted(element.kinds.exact or element.kinds.must or ())
        icon_uri = next((uri for k in kinds if (uri := icon(k)) is not None), None)
        severities = {
            s: on_record[(key, s)] for s in ("error", "warning", "info") if on_record[(key, s)]
        }
        badges: Json = {}
        if severities:
            badges["findings"] = severities
        if element.lifecycle_status is not None:
            badges["lifecycle_status"] = element.lifecycle_status
        if element.templates:
            badges["templates"] = sorted({entry.of for entry in element.templates})
        if element.satisfies:
            badges["requirements"] = len(element.satisfies)
        if key in shape.elsewhere:
            badges["elsewhere"] = list(shape.elsewhere[key])
        if key in geometry.fallbacks:
            badges["also_in"] = sorted(shape.parents[key] - {geometry.fallbacks[key]})
        stored = next((b for b in view.boxes if b.element == key), None)
        boxes.append(
            {
                "element": key,
                "label": element.name,
                "rect": _rect(geometry.rects[key]),
                "stored": None if stored is None else _rect(geometry.relative[key]),
                "kinds": kinds,
                "icon": icon_uri,
                "frame": key == shape.frame,
                "collapsed": key in shape.collapsed,
                "provisional": key in geometry.provisional,
                "grown": key in geometry.grown,
                "revealed": key in revealed,
                "badges": badges,
            }
        )
    regions: list[Json] = []
    for pair in sorted(shape.overlaps, key=sorted):
        a, b = sorted(pair)
        if a not in geometry.rects or b not in geometry.rects:
            continue
        overlap = geometry.rects[a].intersection(geometry.rects[b])
        if overlap is None:
            continue
        inside = sorted(e for e in shape.drawn if pair <= shape.parents.get(e, frozenset()))
        regions.append({"boxes": [a, b], "rect": _rect(overlap), "elements": inside})
    outlines: list[Json] = []
    for root in sorted(view.instances):
        members = [
            geometry.rects[e]
            for e in sorted(shape.drawn)
            if e in geometry.rects
            and any(entry.root == root for entry in model.elements[e].templates)
        ]
        if members:
            outlines.append({"instance": root, "rects": [_rect(_around(members))]})
    ports = [
        {
            "port": port,
            "element": model.ports[port].element,
            "side": side,
            "point": _point(point),
            "direction": model.ports[port].direction,
        }
        for port, (point, side) in sorted(geometry.ports.items())
    ]
    edges: list[Json] = []
    for edge, (points, dotted), node in zip(
        shape.edges, geometry.routes, geometry.end_nodes, strict=True
    ):
        kinds = sorted(
            {k for c in edge.connections for k in (model.connections[c].kinds.exact or ())}
        )
        outside = edge.source.outside or edge.target.outside
        edges.append(
            {
                "connections": list(edge.connections),
                "count": len(edge.connections),
                "from_port": edge.source.port,
                "to_port": edge.target.port,
                "kinds": kinds,
                "route": [_point(p) for p in points],
                "dotted": None if dotted is None else list(dotted),
                "end": None if node is None else {"point": _point(node), "element": outside},
            }
        )
    fallbacks = [
        {
            "element": key,
            "drawn_in": parent,
            "linked_from": sorted(shape.parents[key] - {parent}),
        }
        for key, parent in sorted(geometry.fallbacks.items())
    ]
    # Elements the scene names without drawing them: badges' parents and outside ends.
    mentioned = {e for b in boxes for e in b["badges"].get("elsewhere", [])}
    mentioned |= {e for b in boxes for e in b["badges"].get("also_in", [])}
    mentioned |= {e["end"]["element"] for e in edges if e["end"] and e["end"]["element"]}
    of = view.of if view.of in model.elements else None
    json: Json = {
        "view": view.id,
        "name": view.name,
        "of": None if of is None else {"element": of, "path": model.path(of) or of},
        "mode": shape.mode,
        "revision": revision,
        "boxes": boxes,
        "regions": regions,
        "outlines": outlines,
        "ports": ports,
        "edges": edges,
        "fallbacks": fallbacks,
        "problems": list(geometry.problems),
        "metrics": _metrics(shape, geometry),
        "names": {e: model.path(e) or e for e in sorted(mentioned - set(geometry.rects))},
        "style": STYLE,
    }
    return Scene(view.id, shape.mode, shape, geometry, json)


def _depth(shape: Structure, geometry: Geometry, box: str) -> int:
    """How many drawn boxes a box is inside: boxes are listed outer first, the order they
    are drawn in."""
    seen: set[str] = set()
    depth, level = 0, {box}
    while True:
        level = {p for b in level for p in shape.parents.get(b, ()) if p in geometry.rects} - seen
        if not level:
            return depth
        seen |= level
        depth += 1


def _rect(rect: Rect) -> Json:
    return {"x": rect.x, "y": rect.y, "width": rect.width, "height": rect.height}


def _point(point: Point) -> Json:
    return {"x": point.x, "y": point.y}


def _around(rects: Sequence[Rect]) -> Rect:
    x, y = min(r.x for r in rects), min(r.y for r in rects)
    right, bottom = max(r.right for r in rects), max(r.bottom for r in rects)
    return Rect(x, y, right - x, bottom - y)


# ---- metrics (ADR 0022 §9)


def _metrics(shape: Structure, geometry: Geometry) -> Json:
    segments = [
        (i, a, b)
        for i, (points, _) in enumerate(geometry.routes)
        for a, b in itertools.pairwise(points)
    ]
    boxes = [
        (i, a, b, min(a.x, b.x), max(a.x, b.x), min(a.y, b.y), max(a.y, b.y))
        for i, a, b in segments
    ]
    crossings = sum(
        1
        for x, (i, a, b, x0, x1, y0, y1) in enumerate(boxes)
        for j, c, d, u0, u1, v0, v1 in boxes[x + 1 :]
        if i != j and u0 <= x1 and x0 <= u1 and v0 <= y1 and y0 <= v1 and _cross(a, b, c, d)
    )
    lengths = [
        sum(abs(q.x - p.x) + abs(q.y - p.y) for p, q in itertools.pairwise(points))
        for points, _ in geometry.routes
    ]
    bends = sum(_bends(points) for points, _ in geometry.routes)
    area = _around(list(geometry.rects.values())) if geometry.rects else Rect(0, 0, 0, 0)
    return {
        "crossings": crossings,
        "bends": bends,
        "target_length": TARGET_LENGTH,
        "longest": max(lengths, default=0),
        "shortest": min(lengths, default=0),
        "length_outliers": sum(
            1 for n in lengths if 2 * n < TARGET_LENGTH or n > 2 * TARGET_LENGTH
        ),
        "area": area.width * area.height,
        "violations": _violations(shape, geometry),
        "provisional": len(geometry.provisional),
        "grown": len(geometry.grown),
        "pushed": len(geometry.pushed),
        "directed": sorted(k for k, d in geometry.directed.items() if d),
        "fallbacks": len(geometry.fallbacks),
    }


def _bends(points: Sequence[Point]) -> int:
    turns = 0
    for p, q, r in zip(points, points[1:], points[2:], strict=False):
        if (q.x - p.x) * (r.y - q.y) != (q.y - p.y) * (r.x - q.x):
            turns += 1
    return turns


def _cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    """Whether two segments cross properly, in integers."""

    def side(p: Point, q: Point, r: Point) -> int:
        value = (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x)
        return (value > 0) - (value < 0)

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _violations(shape: Structure, geometry: Geometry) -> int:
    """Breaches of C1, C2 and overlap (ADR 0021 §2), allowing for fallbacks."""
    rects: Mapping[str, Rect] = geometry.rects
    count = 0
    for box, parents in shape.parents.items():
        if box not in rects:
            continue
        within = {geometry.fallbacks[box]} if box in geometry.fallbacks else parents
        count += sum(1 for p in within if p in rects and not rects[p].contains(rects[box]))
    boxes = sorted(rects)
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            if a in shape.parents.get(b, ()) or b in shape.parents.get(a, ()):
                continue
            if _nested(shape, a, b):
                continue
            pair = frozenset({a, b})
            given_up = any(pair <= cluster for cluster in geometry.unarranged)
            must = pair in shape.overlaps and not given_up and not pair & set(geometry.fallbacks)
            if must != rects[a].overlaps(rects[b]):
                count += 1
    return count


def _nested(shape: Structure, a: str, b: str) -> bool:
    """Whether one box is drawn inside the other, through drawn ancestors."""

    def inside(x: str, y: str) -> bool:
        seen: set[str] = set()
        stack = list(shape.parents.get(x, ()))
        while stack:
            p = stack.pop()
            if p == y:
                return True
            if p not in seen:
                seen.add(p)
                stack.extend(shape.parents.get(p, ()))
        return False

    return inside(a, b) or inside(b, a)
