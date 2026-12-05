"""Drift between the model's `requires` connections and the code's imports (ADR 0030 §4,
§5), over the lifted imports (`pernocta.code.lifting`).

| Code | Finding |
|---|---|
| D2 | An undeclared dependency: a lifted edge with no `requires` connection between its |
|    | elements or their ancestors (warning; info when a connection only may be one) |
| D3 | An unsupported connection: a `requires` connection with no lifted edge behind it, |
|    | unless it has `attrs.asserted = true` (warning; info while some of its source's |
|    | imports are unknown) |
| D10 | A dependency the code has that an invariant forbids: error along imports that |
|     | chain file to file, warning along a path that connects only through elements |

Each is info while an element it involves is before `implementation` (ADR 0019). A
connection counts between the elements owning its ports, and covers a lifted edge between
their descendants. A connection D3 can't check, because nothing its source owns has
imports read or its target owns no code, has no finding.

D10 checks the invariants over a kind `requires` is, or refines, on the lifted imports. A
place there is an element and a file. An import is a step from where it is written to
where what it names is, and a file is loaded whole, so its places reach one another: a
path along those is definite. Entering an element through one file and leaving through
another only may connect. An element, or one of its ancestors, that an invariant
references is covered by it; a port stands for nothing here, since an import names no port.
Where one undeclared lifted edge alone breaks a `no_path` invariant, D10 replaces its D2.
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from pernocta.check.bindings import early
from pernocta.check.invariants import in_graph, members, shortest_path
from pernocta.code.lifting import Extracted, Lifted, Place
from pernocta.code.ownership import Ownership
from pernocta.model.records import Invariant
from pernocta.problems import Finding, Location, Severity
from pernocta.registry import Registry
from pernocta.sets.logic import Answer
from pernocta.store import LoadResult
from pernocta.vocabulary import REQUIRES

ASSERTED = "asserted"
_THROUGH = ""  # the file of an element's own place, which every place of it reaches


@dataclass(frozen=True)
class _Declared:
    source: str  # element IDs
    target: str
    definite: bool
    connection: str


def edge_findings(
    project: LoadResult,
    registry: Registry,
    pernocta_dir: Path,
    root: Path,
    extracted: Extracted,
    ownership: Ownership,
) -> list[Finding]:
    return _Checker(project, registry, pernocta_dir, root, extracted, ownership).run()


class _Checker:
    def __init__(
        self,
        project: LoadResult,
        registry: Registry,
        pernocta_dir: Path,
        root: Path,
        extracted: Extracted,
        ownership: Ownership,
    ) -> None:
        self.project = project
        self.model = project.model
        self.kinds = registry.kind_domain("connection")
        self.element_kinds = registry.kind_domain("element")
        self.pernocta_dir = pernocta_dir
        self.root = root
        self.extracted = extracted
        self.ownership = ownership
        self.edges = extracted.edges()
        self.declared = self._declared()
        self.invariants = [
            i
            for i in sorted(self.model.invariants.values(), key=lambda i: i.id)
            if self.kinds.has(self.kinds.close({REQUIRES}), i.kind) is Answer.YES
        ]

    def run(self) -> list[Finding]:
        return [*self._d2(), *self._d3(), *self._d10()]

    def _declared(self) -> list[_Declared]:
        model = self.model
        found: list[_Declared] = []
        for c in sorted(model.connections.values(), key=lambda c: c.id):
            source, target = model.ports.get(c.from_port), model.ports.get(c.to_port)
            if source is None or target is None:
                continue
            answer = in_graph(self.kinds, REQUIRES, c.kinds.must, c.kinds.may)
            if answer is not Answer.NO and source.element != target.element:
                found.append(_Declared(source.element, target.element, answer is Answer.YES, c.id))
        return found

    # ---- D2

    def _d2(self) -> list[Finding]:
        findings: list[Finding] = []
        for (source, target), imports in self.edges.items():
            above = {source, *self.model.ancestors(source)}
            below = {target, *self.model.ancestors(target)}
            covering = [d for d in self.declared if d.source in above and d.target in below]
            if any(d.definite for d in covering) or self._forbidden(source, target):
                continue
            first = imports[0]
            count = f"{len(imports)} imports" if len(imports) > 1 else "1 import"
            message = (
                f"requires {self._name(target)} in the code ({count}, first "
                f"`{first.symbol}`), and no `requires` connection says so"
            )
            if covering:
                shown = ", ".join(d.connection for d in covering)
                message += f": {shown} only may be one"
            quiet = covering or self._early(source, target)
            severity = Severity.INFO if quiet else Severity.WARNING
            findings.append(Finding("D2", severity, message, self._at(first, source)))
        return findings

    def _forbidden(self, source: str, target: str) -> bool:
        """Whether an edge from `source` to `target` alone breaks a `no_path` invariant."""
        for invariant in self.invariants:
            if invariant.shape != "no_path":
                continue
            blocked = self._covered(invariant.unless_through)
            if source in blocked or target in blocked:
                continue
            starts = [m for m in self._members(invariant.from_refs) if source in self._under(m)]
            ends = [m for m in self._members(invariant.to_refs) if target in self._under(m)]
            if any(s != e for s in starts for e in ends):
                return True
        return False

    # ---- D3

    def _d3(self) -> list[Finding]:
        findings: list[Finding] = []
        model = self.model
        bound, read = self.ownership.bound, self.extracted.read
        for d in self.declared:
            connection = model.connections[d.connection]
            if not d.definite or connection.attrs.get(ASSERTED) is True:
                continue
            if d.source in model.ancestors(d.target) or d.target in model.ancestors(d.source):
                continue
            sources, targets = self._under(d.source), self._under(d.target)
            if not sources & read or not targets & bound:
                continue
            if any(a in sources and b in targets for a, b in self.edges):
                continue
            unknown = sorted({f for e in sources for f in self.extracted.unknown.get(e, ())})
            message = (
                f"no import behind it: no code {self._name(d.source)} owns imports what "
                f"{self._name(d.target)} owns. If the dependency is real but no import "
                "shows it, say `attrs.asserted = true`"
            )
            if unknown:
                more = f" and {len(unknown) - 1} more" if len(unknown) > 1 else ""
                message += f" (the imports of {unknown[0]}{more} are unknown)"
            quiet = unknown or self._early(d.source, d.target)
            severity = Severity.INFO if quiet else Severity.WARNING
            where = self.project.locate("connection", d.connection)
            findings.append(Finding("D3", severity, message, where))
        return findings

    # ---- D10

    def _d10(self) -> list[Finding]:
        if not self.invariants:
            return []
        definite, possible = self._graphs()
        findings: list[Finding] = []
        for invariant in self.invariants:
            found = self._violation(invariant, definite, possible)
            if found is not None:
                findings.append(found)
        return findings

    def _graphs(self) -> tuple[dict[Place, set[Place]], dict[Place, set[Place]]]:
        """The definite steps between places, and with them the possible ones."""
        definite: defaultdict[Place, set[Place]] = defaultdict(set)
        by_file: defaultdict[str, set[Place]] = defaultdict(set)
        for lifted in self.extracted.imports:
            by_file[lifted.source.file].add(lifted.source)
            by_file[lifted.target.file].add(lifted.target)
            if lifted.source != lifted.target:
                definite[lifted.source].add(lifted.target)
        for places in by_file.values():
            for place in places:
                definite[place] |= places - {place}
        possible: defaultdict[Place, set[Place]] = defaultdict(set)
        for place, following in definite.items():
            possible[place] |= following
        for places in by_file.values():
            for place in places:
                through = Place(place.element, _THROUGH)
                possible[place].add(through)
                possible[through].add(place)
        return dict(definite), dict(possible)

    def _violation(
        self,
        invariant: Invariant,
        definite: Mapping[Place, set[Place]],
        possible: Mapping[Place, set[Place]],
    ) -> Finding | None:
        places = sorted(possible)
        blocked_elements = self._covered(invariant.unless_through)
        blocked = {p for p in places if p.element in blocked_elements}

        def at(elements: set[str]) -> set[Place]:
            return {p for p in places if p.element in elements} - blocked

        if invariant.shape == "no_path":
            searches: list[tuple[list[Place], set[Place]]] = []
            sources = self._members(invariant.from_refs)
            targets = self._members(invariant.to_refs)
            shared = set(sources) & set(targets)
            apart = {e for m in sources if m not in shared for e in self._under(m)}
            if apart:
                ends = {e for m in targets for e in self._under(m)}
                searches.append((sorted(at(apart)), at(ends)))
            for member in sorted(shared):
                ends = {e for m in targets if m != member for e in self._under(m)}
                searches.append((sorted(at(self._under(member))), at(ends)))
            for graph, severity in ((definite, Severity.ERROR), (possible, Severity.WARNING)):
                for starts, ends in searches:
                    path = shortest_path(starts, ends, graph, blocked)
                    if path is not None:
                        return self._finding(invariant, severity, path)
            return None
        inside = at(self._covered(invariant.within))
        for graph, severity in ((definite, Severity.ERROR), (possible, Severity.WARNING)):
            among = {p: qs & inside for p, qs in graph.items() if p in inside}
            backwards: defaultdict[Place, set[Place]] = defaultdict(set)
            for place, following in among.items():
                for other in following:
                    backwards[other].add(place)
            for place in sorted(p for p in inside if p.file != _THROUGH):
                path = _cycle(place, among, backwards)
                if path is not None:
                    return self._finding(invariant, severity, path)
        return None

    def _finding(self, invariant: Invariant, severity: Severity, path: list[Place]) -> Finding:
        crossings = [
            self._import(a, b)
            for a, b in pairwise(path)
            if a.element != b.element and a.file != _THROUGH and b.file != _THROUGH
        ]
        evidence = [c for c in crossings if c is not None]
        route: list[str] = []
        for place in path:
            if not route or route[-1] != place.element:
                route.append(place.element)
        shown = " → ".join(self._name(e) for e in route)
        imports = ", ".join(f"{c.source.file} imports `{c.found.specifier}`" for c in evidence)
        verb = "is violated" if severity is Severity.ERROR else "may be violated"
        message = f"{verb} in the code along kind {invariant.kind!r}: {shown} ({imports})"
        if severity is Severity.WARNING:
            message += ", entering an element through one file and leaving through another"
        if any(self._early(e) for e in route):
            severity = Severity.INFO
        if evidence:
            where = self._at(evidence[0], invariant.id)
        else:
            where = self.project.locate("invariant", invariant.id)
        return Finding("D10", severity, message, where)

    def _import(self, source: Place, target: Place) -> Lifted | None:
        return next(
            (i for i in self.extracted.imports if i.source == source and i.target == target),
            None,
        )

    # ---- helpers

    def _members(self, refs: Iterable[str]) -> list[str]:
        """The elements an invariant's references stand for; ports stand for nothing."""
        found = members(self.model, refs, self.element_kinds)
        return [m for m in found if m in self.model.elements]

    def _under(self, element: str) -> set[str]:
        return {element, *self.model.descendants(element)}

    def _covered(self, refs: Iterable[str]) -> set[str]:
        return {e for m in self._members(refs) for e in self._under(m)}

    def _early(self, *elements: str) -> bool:
        model = self.model
        return any(
            e in model.elements and early(model.elements[e].lifecycle_status) for e in elements
        )

    def _name(self, element: str) -> str:
        return self.model.path(element) or element

    def _at(self, lifted: Lifted, record: str) -> Location:
        """An import's place, as findings give it: relative to `pernocta/`."""
        file = Path(os.path.relpath(self.root / lifted.source.file, self.pernocta_dir))
        return Location(file, lifted.found.range.start.line, record)


def _cycle(
    start: Place, graph: Mapping[Place, set[Place]], backwards: Mapping[Place, set[Place]]
) -> list[Place] | None:
    """A shortest cycle through `start` that visits another element's file."""
    there, back = _tree(start, graph), _tree(start, backwards)
    met = [p for p in there if p in back and p.element != start.element and p.file != _THROUGH]
    if not met:
        return None
    other = min(met, key=lambda p: (there[p][1] + back[p][1], p))
    path = [other]
    while (previous := there[path[-1]][0]) is not None:
        path.append(previous)
    path.reverse()
    while (following := back[path[-1]][0]) is not None:
        path.append(following)
    return path


def _tree(start: Place, graph: Mapping[Place, set[Place]]) -> dict[Place, tuple[Place | None, int]]:
    """Breadth first from `start`: each place reached, with the one before it and its depth."""
    reached: dict[Place, tuple[Place | None, int]] = {start: (None, 0)}
    layer = [start]
    while layer:
        following: list[Place] = []
        for place in layer:
            for other in sorted(graph.get(place, ())):
                if other not in reached:
                    reached[other] = (place, reached[place][1] + 1)
                    following.append(other)
        layer = following
    return reached
