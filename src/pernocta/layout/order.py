"""Cycles, layers and crossing reduction for one level (ADR 0022 §5): the Sugiyama
framework's first stages, in integers and exact fractions, ties broken by node key."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

DIRECTED_SHARE = Fraction(1, 10)  # at most this share of edges reversed: directed
SWEEPS = 8


def feedback_edges(nodes: Sequence[str], edges: Sequence[tuple[str, str]]) -> set[int]:
    """The edges (by index) a greedy heuristic reverses to break every cycle (Eades, Lin
    and Smyth): sinks go last, sources first, and otherwise the node with the most
    outgoing over incoming edges goes next, ties by key."""
    out_edges: defaultdict[str, set[int]] = defaultdict(set)
    in_edges: defaultdict[str, set[int]] = defaultdict(set)
    for index, (u, v) in enumerate(edges):
        if u != v:
            out_edges[u].add(index)
            in_edges[v].add(index)
    remaining = set(nodes)
    alive = {i for i, (u, v) in enumerate(edges) if u != v}
    first: list[str] = []
    last: list[str] = []

    def degree(node: str, of: defaultdict[str, set[int]]) -> int:
        return len(of[node] & alive)

    while remaining:
        changed = True
        while changed:
            changed = False
            for node in sorted(remaining):
                if degree(node, out_edges) == 0:
                    last.insert(0, node)
                    remaining.discard(node)
                    alive -= in_edges[node]
                    changed = True
            for node in sorted(remaining):
                if degree(node, in_edges) == 0:
                    first.append(node)
                    remaining.discard(node)
                    alive -= out_edges[node]
                    changed = True
        if remaining:
            # The most outgoing over incoming edges goes next; between equals, the one with
            # more edges in all, so that a hub comes before what only it talks to (a
            # service answering its requests goes after it, level with it).
            node = max(
                sorted(remaining),
                key=lambda n: (
                    degree(n, out_edges) - degree(n, in_edges),
                    len(out_edges[n]) + len(in_edges[n]),
                ),
            )
            first.append(node)
            remaining.discard(node)
            alive -= out_edges[node] | in_edges[node]
    position = {node: i for i, node in enumerate(first + last)}
    return {i for i, (u, v) in enumerate(edges) if u != v and position[u] > position[v]}


def is_directed(nodes: Sequence[str], edges: Sequence[tuple[str, str]]) -> bool:
    """Whether a level has a direction worth laying out left to right (ADR 0022 §5). An
    edge reversed against the flow counts against it, unless its opposite is an edge too:
    a request and its response are a pair, not a cycle in the flow."""
    proper = [e for e in edges if e[0] != e[1]]
    if not proper:
        return False
    pairs = set(proper)
    against = [i for i in feedback_edges(nodes, proper) if proper[i][::-1] not in pairs]
    return Fraction(len(against), len(proper)) <= DIRECTED_SHARE


def layers(
    nodes: Sequence[str], edges: Sequence[tuple[str, str]], directed: bool
) -> dict[str, int]:
    """Each connected node's layer: along the flow (longest path) when directed, else by
    breadth-first distance from the most connected node of its component."""
    proper = [(u, v) for u, v in edges if u != v]
    connected = sorted({n for e in proper for n in e} & set(nodes))
    if directed:
        flipped = feedback_edges(connected, proper)
        dag = [(v, u) if i in flipped else (u, v) for i, (u, v) in enumerate(proper)]
        predecessors: defaultdict[str, set[str]] = defaultdict(set)
        for u, v in dag:
            predecessors[v].add(u)
        layer: dict[str, int] = {}

        def visit(node: str) -> int:
            if node not in layer:
                layer[node] = 0  # guards against a cycle left by duplicate edges
                layer[node] = max((visit(p) + 1 for p in sorted(predecessors[node])), default=0)
            return layer[node]

        for node in connected:
            visit(node)
        return layer
    neighbours: defaultdict[str, set[str]] = defaultdict(set)
    for u, v in proper:
        neighbours[u].add(v)
        neighbours[v].add(u)
    layer = {}
    offset = 0
    for start in sorted(connected, key=lambda n: (-len(neighbours[n]), n)):
        if start in layer:
            continue
        queue: deque[str] = deque([start])
        found = {start: 0}
        while queue:
            node = queue.popleft()
            for other in sorted(neighbours[node]):
                if other not in found:
                    found[other] = found[node] + 1
                    queue.append(other)
        for node, depth in found.items():
            layer[node] = depth + offset
        offset += max(found.values()) + 1
    return layer


@dataclass(frozen=True)
class Ordered:
    """Layers in order, with the dummy nodes long edges pass through."""

    layers: list[list[str]]
    links: list[tuple[str, str]]  # between adjacent layers, after dummies
    crossings: int


def order(layer: dict[str, int], edges: Sequence[tuple[str, str]], directed: bool) -> Ordered:
    """Each layer's order, by barycentre sweeps (ADR 0022 §5), with fewest crossings."""
    if not layer:
        return Ordered([], [], 0)
    count = max(layer.values()) + 1
    rows: list[list[str]] = [[] for _ in range(count)]
    for node in sorted(layer):
        rows[layer[node]].append(node)
    links: list[tuple[str, str]] = []
    for index, (u, v) in enumerate(edges):
        if u == v or u not in layer or v not in layer or layer[u] == layer[v]:
            continue
        a, b = (u, v) if layer[u] < layer[v] else (v, u)
        previous = a
        for step in range(layer[a] + 1, layer[b]):
            dummy = f"\0{index:06d}:{step:04d}"  # sorts after real keys, deterministically
            rows[step].append(dummy)
            links.append((previous, dummy))
            previous = dummy
        links.append((previous, b))
    del directed
    best = [list(r) for r in rows]
    best_crossings = _crossings(best, links)
    current = [list(r) for r in rows]
    for sweep in range(SWEEPS):
        downward = sweep % 2 == 0
        indices = range(1, count) if downward else range(count - 2, -1, -1)
        for i in indices:
            fixed = current[i - 1] if downward else current[i + 1]
            current[i] = _by_barycentre(current[i], fixed, links)
        _transpose(current, links)
        found = _crossings(current, links)
        if found < best_crossings:
            best, best_crossings = [list(r) for r in current], found
    return Ordered(best, links, best_crossings)


def _by_barycentre(row: list[str], fixed: list[str], links: list[tuple[str, str]]) -> list[str]:
    where = {node: i for i, node in enumerate(fixed)}
    here = set(row)
    sums: defaultdict[str, list[int]] = defaultdict(list)
    for a, b in links:
        if a in here and b in where:
            sums[a].append(where[b])
        elif b in here and a in where:
            sums[b].append(where[a])

    def key(item: tuple[int, str]) -> tuple[Fraction, int, str]:
        position, node = item
        found = sums.get(node)
        centre = Fraction(sum(found), len(found)) if found else Fraction(position)
        return centre, position, node

    return [node for _, node in sorted(enumerate(row), key=key)]


def _transpose(rows: list[list[str]], links: list[tuple[str, str]]) -> None:
    """Swaps neighbours within a layer while that removes crossings (the transpose
    heuristic), first to last, until no swap helps. Swapping two neighbours changes only the
    crossings between their own links, on each side, so only those are counted: the same
    decision as recounting the gaps beside the layer, in a fraction of the time."""
    layer_of = {node: n for n, row in enumerate(rows) for node in row}
    where = {node: j for row in rows for j, node in enumerate(row)}
    above: defaultdict[str, list[str]] = defaultdict(list)  # neighbours in the layer before
    below: defaultdict[str, list[str]] = defaultdict(list)  # and in the layer after
    for a, b in links:
        low, high = (a, b) if layer_of[a] < layer_of[b] else (b, a)
        below[low].append(high)
        above[high].append(low)

    def crossings(left: str, right: str) -> int:
        """Crossings between the two nodes' links while `left` is left of `right`."""
        found = 0
        for side in (above, below):
            theirs = [where[q] for q in side.get(right, ())]
            if theirs:
                found += sum(1 for p in side.get(left, ()) for q in theirs if where[p] > q)
        return found

    improved = True
    while improved:
        improved = False
        for row in rows:
            for i in range(len(row) - 1):
                u, v = row[i], row[i + 1]
                if crossings(v, u) < crossings(u, v):
                    row[i], row[i + 1] = v, u
                    where[u], where[v] = i + 1, i
                    improved = True


def _crossings(rows: list[list[str]], links: list[tuple[str, str]]) -> int:
    where = {node: (i, j) for i, row in enumerate(rows) for j, node in enumerate(row)}
    by_gap: defaultdict[int, list[tuple[int, int]]] = defaultdict(list)
    for a, b in links:
        (la, pa), (lb, pb) = where[a], where[b]
        if la > lb:
            (la, pa), (lb, pb) = (lb, pb), (la, pa)
        by_gap[la].append((pa, pb))
    count = 0
    for pairs in by_gap.values():
        for x, (a1, b1) in enumerate(pairs):
            for a2, b2 in pairs[x + 1 :]:
                if (a1 - a2) * (b1 - b2) < 0:
                    count += 1
    return count
