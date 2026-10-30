"""Layout (ADR 0022): its parts on their own, and properties of whole scenes (§10)."""

from __future__ import annotations

import itertools
import random
import time
from collections.abc import Sequence
from pathlib import Path

import pytest
from conftest import REPO, copy_example
from synthetic import laid_out_routes, length_outliers, level_graphs, synthetic_project

from pernocta import api
from pernocta.layout.clusters import arrange
from pernocta.layout.cost import TARGET_LENGTH, length_cost
from pernocta.layout.level import GAP, lay_out
from pernocta.layout.order import is_directed, layers, order
from pernocta.layout.place import place, push
from pernocta.layout.route import route
from pernocta.layout.shapes import Point, Rect
from pernocta.store import ModelStore

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")


# ---- the parts


def test_lengths_cost_the_same_halved_or_doubled() -> None:
    assert length_cost(TARGET_LENGTH) == 0
    for factor in (2, 4):
        assert length_cost(TARGET_LENGTH * factor) == length_cost(TARGET_LENGTH // factor)
    assert length_cost(TARGET_LENGTH * 4) > length_cost(TARGET_LENGTH * 2) > 0


def test_direction_and_layers() -> None:
    chain = [("a", "b"), ("b", "c"), ("c", "d")]
    assert is_directed("abcd", chain)
    assert layers("abcd", chain, True) == {"a": 0, "b": 1, "c": 2, "d": 3}
    cycle = [("a", "b"), ("b", "c"), ("c", "a")]
    assert not is_directed("abc", cycle)
    crossed = [("a", "y"), ("b", "x"), ("a", "z")]
    ordered = order(layers("abxyz", crossed, True), crossed, True)
    assert ordered.crossings == 0


def _rects(positions: dict[str, Point], sizes: dict[str, tuple[int, int]]) -> list[Rect]:
    return [Rect(p.x, p.y, *sizes[k]) for k, p in sorted(positions.items())]


def _apart(rects: Sequence[Rect], gap: int = 0) -> bool:
    return not any(
        a.grown(gap // 2).overlaps(b.grown(gap // 2)) for a, b in itertools.combinations(rects, 2)
    )


def test_a_level() -> None:
    rng = random.Random(7)
    sizes = {f"n{i:02d}": (rng.randrange(10, 20), rng.randrange(5, 9)) for i in range(25)}
    keys = sorted(sizes)
    edges = [(rng.choice(keys), rng.choice(keys)) for _ in range(30)]
    laid = lay_out(sizes, edges)
    assert set(laid.positions) == set(sizes)
    assert all(p.x >= 0 and p.y >= 0 for p in laid.positions.values())
    assert _apart(_rects(laid.positions, sizes), GAP)
    # The same, whatever order the inputs come in.
    shuffled = dict(sorted(sizes.items(), key=lambda kv: rng.random()))
    assert lay_out(shuffled, list(reversed(edges))).positions == laid.positions
    diamond = lay_out(
        {k: (10, 6) for k in "abcd"}, [("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")]
    )
    assert diamond.directed
    p = diamond.positions
    assert p["a"].x < p["b"].x < p["d"].x and p["a"].x < p["c"].x < p["d"].x


def test_pushing_and_placing() -> None:
    rects = {"a": Rect(0, 0, 10, 6), "b": Rect(12, 0, 10, 6), "c": Rect(24, 0, 10, 6)}
    pushed = push({**rects, "a": Rect(6, 0, 10, 6)}, ["a"])
    assert set(pushed.moved) == {"b", "c"}  # the push cascades
    assert all(dy == 0 and dx > 0 for dx, dy in pushed.moved.values())
    assert _apart(list(pushed.rects.values()), GAP)
    at, after = place(rects, (10, 6), [Point(5, 3)])
    assert _apart([*after.rects.values(), Rect(at.x, at.y, 10, 6)], GAP)


def _orthogonal(points: Sequence[Point]) -> bool:
    return all(a.x == b.x or a.y == b.y for a, b in itertools.pairwise(points))


def _clear(points: Sequence[Point], obstacles: Sequence[Rect]) -> bool:
    for a, b in itertools.pairwise(points):
        for r in obstacles:
            if (
                a.x == b.x
                and r.x < a.x < r.right
                and min(a.y, b.y) < r.bottom
                and r.y < max(a.y, b.y)
            ):
                return False
            if (
                a.y == b.y
                and r.y < a.y < r.bottom
                and min(a.x, b.x) < r.right
                and r.x < max(a.x, b.x)
            ):
                return False
    return True


def test_routes() -> None:
    assert route(Point(10, 3), "right", Point(30, 3), "left", []) == [Point(10, 3), Point(30, 3)]
    block = Rect(15, -4, 8, 20)
    around_it = route(Point(10, 3), "right", Point(30, 3), "left", [block])
    assert around_it[0] == Point(10, 3) and around_it[-1] == Point(30, 3)
    assert _orthogonal(around_it) and _clear(around_it, [block])
    backwards = route(Point(40, 3), "right", Point(0, 3), "left", [Rect(30, 0, 10, 6)])
    assert _orthogonal(backwards) and _clear(backwards, [Rect(30, 0, 10, 6)])


def _valid(arrangement_rects: dict[str, Rect], groups: list[frozenset[str]]) -> bool:
    """C2 for an arrangement: overlap exactly where members share."""
    sharing = {frozenset(p) for g in groups for p in itertools.combinations(sorted(g), 2)}
    for a, b in itertools.combinations(sorted(arrangement_rects), 2):
        overlap = arrangement_rects[a].overlaps(arrangement_rects[b])
        if overlap != (frozenset({a, b}) in sharing):
            return False
        if arrangement_rects[a].contains(arrangement_rects[b]) or arrangement_rects[b].contains(
            arrangement_rects[a]
        ):
            return False
    return True


def test_every_arrangement_of_three_meets_the_rules() -> None:
    options = [frozenset(g) for g in ("AB", "AC", "BC", "ABC")]
    for count in range(1, len(options) + 1):
        for chosen in itertools.combinations(options, count):
            groups = list(chosen)
            found = arrange(list("ABC"), groups, {}, {})
            assert found.complete
            if found.arrangement is None:
                continue
            rects = found.arrangement.rects
            assert _valid(rects, groups), groups
            for group, start in found.arrangement.shared.items():
                cell = Rect(start.x, start.y, 1, 1)
                inside = {m for m, r in rects.items() if r.contains(cell)}
                assert inside == set(group), (groups, group)


# ---- whole scenes


@pytest.fixture
def example(tmp_path: Path) -> api.Session:
    copy_example(tmp_path / "repo")
    session = api.open_project(tmp_path / "repo", PACKS)
    session.lock(PERSON)
    return session


def _boxes(session: api.Session, view: str) -> dict[str, tuple[int, int, int, int]]:
    model = ModelStore(session.dir).load().model
    return {b.element: (b.x, b.y, b.width, b.height) for b in model.views[view].boxes}


def test_scenes_of_the_example(example: api.Session) -> None:
    for ref in ("quakelog", "usgs_exchange", None):
        view = example.enter(ref, PERSON).view.id
        for mode in ("centered", "focused") if ref else ("focused",):
            scene = example.scene(view, mode).scene  # type: ignore[arg-type]
            assert scene["metrics"]["violations"] == 0, (ref, mode)
            assert not scene["problems"]
            for edge in scene["edges"]:
                points = [Point(p["x"], p["y"]) for p in edge["route"]]
                assert _orthogonal(points)
    # The same scene from a fresh session.
    view = example.resolve("view:quakelog").id
    fresh = api.open_project(example.dir, PACKS)
    mine, theirs = example.scene(view).scene, fresh.scene(view).scene
    assert {**mine, "revision": None} == {**theirs, "revision": None}  # revisions are a session's


def test_synthetic_projects(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    synthetic_project(root, 60, seed=11)
    session = api.open_project(root, tmp_path / "packs")
    started = time.perf_counter()
    view = session.enter(None, PERSON).view.id
    assert time.perf_counter() - started < 10  # generous: tools/bench_layout.py measures
    scene = session.scene(view).scene
    assert scene["metrics"]["violations"] == 0
    for box in scene["boxes"][:5]:
        inner = session.enter(box["element"], PERSON).view.id
        assert session.scene(inner).scene["metrics"]["violations"] == 0


def test_adding_moves_stored_boxes_only_by_pushing(example: api.Session) -> None:
    view = example.enter("quakelog", PERSON).view.id
    before = _boxes(example, view)
    created = example.create(
        "element", {"name": "parser", "parents": ["quakelog"]}, actor=PERSON, view=view, at=(1, 3)
    )
    after = _boxes(example, view)
    new = created.created[0].id
    moved = {k for k in before if before[k] != after[k]}
    scene = example.scene(view).scene
    assert new in after and scene["metrics"]["violations"] == 0
    # What moved was pushed right or down, never anywhere else.
    for key in moved:
        assert after[key][0] >= before[key][0] and after[key][1] >= before[key][1]
        assert after[key][2:] == before[key][2:]
    example.remove(new, PERSON)
    assert {k: v for k, v in _boxes(example, view).items()} == {
        k: v for k, v in after.items() if k != new
    }


def test_laying_out_arranges_clusters(example: api.Session) -> None:
    view = example.enter("quakelog", PERSON).view.id
    a = example.create("element", {"name": "a", "parents": ["quakelog"]}, actor=PERSON)
    b = example.create("element", {"name": "b", "parents": ["quakelog"]}, actor=PERSON)
    example.create(
        "element", {"name": "both", "parents": [a.created[0].id, b.created[0].id]}, actor=PERSON
    )
    assert example.scene(view).scene["problems"]  # stored apart: they fall back
    example.layout(view, actor=PERSON)
    scene = example.scene(view).scene
    assert not scene["problems"] and scene["regions"]
    assert scene["metrics"]["violations"] == 0
    rects = {b["label"]: b["rect"] for b in scene["boxes"]}
    ra, rb = (Rect(**rects[k]) for k in ("a", "b"))
    assert ra.overlaps(rb)


def test_layout_quality_holds() -> None:
    """The thresholds of ADR 0022 §10, on tools/elk_yardstick.py's ten random graphs of 20
    boxes. First measured (2026-10-28) at 94 crossings and 112 length outliers, against
    ELK's 29 and 202; but that harness let each route pass through its own two boxes, and
    81 segments did. Re-measured (2026-10-29) with every box an obstacle, borders avoided,
    request-response pairs kept directed and hubs ahead of what only they talk to: 88
    crossings, 88 outliers, 29 segments along a border, and 116 touches (routes running
    along each other, or a corner on another). Then with touches priced above crossings,
    and routes around boxes trying the heights just past each box in the way: 95
    crossings, 89 outliers, 20 along borders, 48 touches, none through a box. A change that
    does worse fails."""
    from pernocta.layout.cost import crossings
    from pernocta.layout.route import _along, _crosses, touches  # pyright: ignore[reportPrivateUsage]

    graphs = level_graphs(10, 20)
    routes = [laid_out_routes(g) for g in graphs]
    assert sum(crossings(r) for r in routes) <= 100
    assert sum(length_outliers(r) for r in routes) <= 95
    assert sum(touches(r, laid[:i]) for laid in routes for i, r in enumerate(laid)) <= 50
    through = along = 0
    for graph, laid in zip(graphs, routes, strict=True):
        positions = lay_out(graph.sizes, graph.edges).positions
        rects = [Rect(p.x, p.y, *graph.sizes[k]) for k, p in positions.items()]
        for points in laid:
            for a, b in itertools.pairwise(points):
                through += sum(_crosses(a, b, r) for r in rects)
                along += sum(_along(a, b, r) for r in rects)
    assert through == 0
    assert along <= 22


def test_placing_near_neighbours_far_outside() -> None:
    """Neighbours far above and left of the container: the box goes in its corner."""
    at, _ = place({"a": Rect(0, 0, 10, 6)}, (10, 6), [Point(-200, -300)])
    assert at.x >= 0 and at.y >= 0


def test_a_request_and_its_response_keep_a_direction() -> None:
    edges = [("a", "c"), ("b", "c"), ("c", "d"), ("d", "c")]
    assert is_directed("abcd", edges)
    assert not is_directed("abc", [("a", "b"), ("b", "c"), ("c", "a")])
