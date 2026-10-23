"""Invariants (slice 1 step 4f; ADR 0015 §6): properties of paths in one kind's graph.

| Code | Finding |
|---|---|
| G10 | An invariant that is violated (error) or possibly violated (warning) |

Paths run over ports. A connection is an edge of kind *k*'s graph when its kinds include *k*
or a kind refining it: definitely, if its `must` kinds do; possibly, if only its `may`
kinds can. A path passes through an element from an input to an output whose
`affected_by` lists for *k*, or for kinds refining *k*, name that input. A port owned by a
parent takes part as record-format §3.9 says.

In the model a written list is exact (ADR 0018), so a step along one of its entries is
definite; an absent list says nothing, so a step from any input is possible. In a template
context lists are upper bounds, so every step through an element is possible there.

A path of definite connections and definite steps violates the invariant (error); any other
path may violate it (warning); an invariant no path breaks holds.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from pernocta.model.model import Model
from pernocta.model.records import Invariant, Port
from pernocta.registry import Registry
from pernocta.sets.logic import Answer
from pernocta.sets.names import NameSets
from pernocta.store import LoadResult
from pernocta.store.problems import Finding, Location, Severity


@dataclass(frozen=True)
class _Graph:
    """Kind k's graph over ports: each edge, and whether it is definite."""

    edges: dict[str, dict[str, bool]]  # port → next port → definite?


def invariant_findings(project: LoadResult, registry: Registry) -> list[Finding]:
    findings: list[Finding] = []
    domain = registry.kind_domain("connection")
    spaces: list[tuple[Model, Callable[[str, str], Location], bool]] = [
        (project.model, project.locate, False),
        *((c.model, c.locate, True) for _, c in sorted(registry.templates.items())),
    ]
    for model, locate, definite_only in spaces:
        checker = _Checker(model, domain, exact_lists=not definite_only)
        for invariant in sorted(model.invariants.values(), key=lambda i: i.id):
            for finding in checker.check(invariant, locate):
                if not definite_only or finding.severity is Severity.ERROR:
                    findings.append(finding)
    return findings


class _Checker:
    def __init__(self, model: Model, domain: NameSets, exact_lists: bool) -> None:
        self.model = model
        self.domain = domain
        self.exact_lists = exact_lists  # in the model; in templates, lists are upper bounds
        self.graphs: dict[str, _Graph] = {}

    # ---- the graph of one kind

    def graph(self, kind: str) -> _Graph:
        if kind not in self.graphs:
            self.graphs[kind] = self._build(kind)
        return self.graphs[kind]

    def _edge(self, kind: str, must: frozenset[str], may: frozenset[str] | None) -> Answer:
        """Whether a connection with these kinds is an edge of `kind`'s graph."""
        if self.domain.has(self.domain.close(must), kind) is Answer.YES:
            return Answer.YES
        if may is None:
            return Answer.UNKNOWN
        possible = self.domain.has(self.domain.close(may), kind)
        return Answer.NO if possible is Answer.NO else Answer.UNKNOWN

    def _build(self, kind: str) -> _Graph:
        model = self.model
        edges: defaultdict[str, dict[str, bool]] = defaultdict(dict)
        for connection in model.connections.values():
            if connection.from_port not in model.ports or connection.to_port not in model.ports:
                continue
            answer = self._edge(kind, connection.kinds.must, connection.kinds.may)
            if answer is not Answer.NO:
                definite = answer is Answer.YES or edges[connection.from_port].get(
                    connection.to_port, False
                )
                edges[connection.from_port][connection.to_port] = definite
        for port in model.ports.values():
            # Through an element, from an input to an output.
            if port.direction == "produces":
                listed = self._listed(port, kind) is not None and self.exact_lists
                for source in self._affecting(port, kind):
                    edges[source][port.id] = edges[source].get(port.id, False) or listed
            elif model.children(port.element):
                # An input a parent owns may reach every output its children provide.
                owned = set(model.ports_of(port.element))
                for target in model.boundary(port.element):
                    if model.ports[target].direction == "produces" and target not in owned:
                        edges[port.id].setdefault(target, False)
        return _Graph(dict(edges))

    def _affecting(self, port: Port, kind: str) -> Iterable[str]:
        """The inputs a path of `kind` may come through to reach output `port`."""
        model = self.model
        owner = port.element
        listed = self._listed(port, kind)
        if listed is not None:
            return sorted(
                p for p in listed if p in model.ports and model.ports[p].direction == "consumes"
            )
        if model.children(owner):
            return sorted(
                p for p in model.boundary(owner) if model.ports[p].direction == "consumes"
            )
        return sorted(p for p in model.ports_of(owner) if model.ports[p].direction == "consumes")

    def _listed(self, port: Port, kind: str) -> frozenset[str] | None:
        """The output's list for `kind`, with the lists for kinds refining it; None if it has
        no list for `kind` (every input)."""
        if kind not in port.affected_by:
            return None
        found = set(port.affected_by[kind])
        for other, listed in port.affected_by.items():
            if other != kind and self.domain.has(self.domain.close({other}), kind) is Answer.YES:
                found |= listed
        return frozenset(found)

    # ---- one invariant

    def _ports(self, refs: Iterable[str]) -> set[str]:
        """The ports an invariant's references cover: a port, or every port of an element
        and of its descendants."""
        model = self.model
        found: set[str] = set()
        for ref in refs:
            if ref in model.ports:
                found.add(ref)
            elif ref in model.elements:
                for element in (ref, *model.descendants(ref)):
                    found.update(model.ports_of(element))
        return found

    def check(self, invariant: Invariant, locate: Callable[[str, str], Location]) -> list[Finding]:
        edges = self.graph(invariant.kind).edges
        blocked = self._ports(invariant.unless_through)
        where = locate("invariant", invariant.id)
        if invariant.shape == "no_path":
            return self._no_path(invariant, edges, blocked, where)
        return self._no_cycle(invariant, edges, blocked, where)

    def _no_path(
        self,
        invariant: Invariant,
        edges: dict[str, dict[str, bool]],
        blocked: set[str],
        where: Location,
    ) -> list[Finding]:
        starts = sorted(self._ports(invariant.from_refs) - blocked)
        ends = self._ports(invariant.to_refs) - blocked
        return self._graded(invariant, starts, ends, edges, blocked, replace(where, field="from"))

    def _no_cycle(
        self,
        invariant: Invariant,
        edges: dict[str, dict[str, bool]],
        blocked: set[str],
        where: Location,
    ) -> list[Finding]:
        inside = self._ports(invariant.within) - blocked
        among = {
            source: {t: d for t, d in targets.items() if t in inside}
            for source, targets in edges.items()
            if source in inside
        }
        where = replace(where, field="within")
        definite = {s: {t: d for t, d in ts.items() if d} for s, ts in among.items()}
        for graph, severity in ((definite, Severity.ERROR), (among, Severity.WARNING)):
            for start in sorted(inside):
                path = self._search([start], {start}, graph, blocked)
                if path is not None:
                    return [self._finding(invariant, severity, path, where)]
        return []

    def _graded(
        self,
        invariant: Invariant,
        starts: list[str],
        ends: set[str],
        edges: dict[str, dict[str, bool]],
        blocked: set[str],
        where: Location,
    ) -> list[Finding]:
        """A definite path is a violation; failing that, a possible one may be."""
        definite = {s: {t: d for t, d in ts.items() if d} for s, ts in edges.items()}
        for graph, severity in ((definite, Severity.ERROR), (edges, Severity.WARNING)):
            path = self._search(starts, ends, graph, blocked)
            if path is not None:
                return [self._finding(invariant, severity, path, where)]
        return []

    def _finding(
        self, invariant: Invariant, severity: Severity, path: list[str], where: Location
    ) -> Finding:
        shown = " → ".join(self._show(p) for p in path)
        if severity is Severity.ERROR:
            message = f"is violated along kind {invariant.kind!r}: {shown}"
        else:
            message = f"may be violated along kind {invariant.kind!r}: {shown}"
        return Finding("G10", severity, message, where)

    @staticmethod
    def _search(
        starts: list[str],
        ends: set[str],
        edges: dict[str, dict[str, bool]],
        blocked: set[str],
    ) -> list[str] | None:
        """A shortest path of at least one edge from a start to an end, avoiding blocked
        ports. A start may also be an end: then the path is a cycle."""
        previous: dict[str, str | None] = {start: None for start in starts}
        queue = deque(starts)
        while queue:
            current = queue.popleft()
            for target in sorted(edges.get(current, {})):
                if target in blocked:
                    continue
                if target in ends:
                    path = [target, current]
                    node = previous[current]
                    while node is not None:
                        path.append(node)
                        node = previous[node]
                    return list(reversed(path))
                if target not in previous:
                    previous[target] = current
                    queue.append(target)
        return None

    def _show(self, port: str) -> str:
        return self.model.port_path(port) or port
