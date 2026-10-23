"""Kind checks (slice 1 step 4b; ADR 0015 §2, §3, §7): graded and three-valued.

| Code | Finding |
|---|---|
| G1 | A connection's kinds don't fit one of its ports' kinds |
| G4 | Something of a kind a project convention covers lacks the kinds it requires |
| S8 | (also) an `affected_by` list for a kind its port can't carry |

G2 and G3 checked kinds that protocols required; they went with protocols (ADR 0017), and
templates' conformance checks take their place.

Kinds are closed world (ADR 0015 §2): what a thing's `kinds` don't include, closed upwards,
it doesn't have. Where one record's kinds bound another's, as a port's bound its
connections', the bounded interval must lie within the bound's (`NameSets.within`): `must`
is the meaning a thing has at least, `may` the meaning it has at most.

A problem that holds for every set of kinds the intervals allow is an error. One that holds
for some is a possible problem: a warning, or info where the doubt is an open design
decision (`basis = "open"`), as for every graded check (partial-knowledge §5). Absent kinds
are `[∅, ⊤]`, so they make problems possible: noisy on purpose, like absent types (types.md
T-11).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from pernocta.model.records import Connection, NameSet, Port
from pernocta.registry import Registry
from pernocta.sets.logic import Answer
from pernocta.sets.names import Names, NameSets
from pernocta.store import LoadResult
from pernocta.store.problems import Finding, Location, Severity


@dataclass(frozen=True)
class _Kinds:
    """A kind interval, closed upwards: what a thing definitely has, and may have."""

    must: frozenset[str]
    may: Names
    open: bool  # the interval's doubt is an open decision


def kind_findings(project: LoadResult, registry: Registry) -> list[Finding]:
    return _Checker(project, registry).run()


class _Checker:
    def __init__(self, project: LoadResult, registry: Registry) -> None:
        self.project = project
        self.model = project.model
        self.registry = registry
        self.domain: NameSets = registry.kind_domain("connection")
        self.findings: list[Finding] = []

    # ---- three-valued questions about kind intervals

    def kinds(self, value: NameSet) -> _Kinds:
        may = None if value.may is None else self.domain.close(value.may)
        return _Kinds(self.domain.close(value.must), may, value.basis == "open")

    def has(self, kinds: _Kinds, name: str) -> Answer:
        """Whether a thing with these kinds has kind `name`."""
        if self.domain.has(kinds.must, name) is Answer.YES:
            return Answer.YES
        if kinds.may is None:
            return Answer.UNKNOWN
        return Answer.NO if self.domain.has(kinds.may, name) is Answer.NO else Answer.UNKNOWN

    def _possible(self, *intervals: _Kinds) -> Severity:
        return Severity.INFO if any(k.open for k in intervals) else Severity.WARNING

    def _add(self, code: str, severity: Severity, message: str, where: Location) -> None:
        self.findings.append(Finding(code, severity, message, where))

    def _where(self, record_type: str, key: str, field: str) -> Location:
        return replace(self.project.locate(record_type, key), field=field)

    def _port(self, port: Port) -> str:
        return self.model.port_path(port.id) or port.id

    # ---- the checks

    def run(self) -> list[Finding]:
        for connection in sorted(self.model.connections.values(), key=lambda c: c.id):
            ports = self.model.ports
            ends = [ports.get(connection.from_port), ports.get(connection.to_port)]
            where = self._where("connection", connection.id, "kinds")
            for port in ends:
                if port is not None:
                    self._fit(connection, port, where)
        self._conventions()
        self._lists()
        return self.findings

    def _fit(self, connection: Connection, port: Port, where: Location) -> None:
        """G1: the connection's kinds lie within the port's."""
        mine, theirs = connection.kinds, port.kinds
        fit = self.domain.within(mine.must, mine.may, theirs.must, theirs.may)
        name = self._port(port)
        if fit.answer is Answer.NO:
            if fit.outside:
                message = (
                    f"the connection is of kind {fit.outside[0]!r}, which port {name} "
                    "doesn't take part in"
                )
            else:
                message = (
                    f"port {name} takes part only in connections of kind {fit.missing[0]!r}; "
                    "this one isn't"
                )
            self._add("G1", Severity.ERROR, message, where)
        elif fit.answer is Answer.UNKNOWN:
            if mine.may is None:
                doubt = "the connection's kinds aren't known"
            elif fit.outside:
                doubt = f"it may be of kind {', '.join(map(repr, fit.outside))}"
            else:
                doubt = f"it may not be of kind {', '.join(map(repr, fit.missing))}"
            self._add(
                "G1",
                self._possible(self.kinds(mine), self.kinds(theirs)),
                f"the connection's kinds may not fit port {name}'s: {doubt}",
                where,
            )

    def _conventions(self) -> None:
        """G4: whatever has a kind a convention covers has the kinds it requires."""
        conventions = self.project.config.kind_conventions
        if not conventions:
            return
        things: list[tuple[str, NameSet, Location]] = []
        for port in sorted(self.model.ports.values(), key=lambda p: p.id):
            things.append((f"port {port.name}", port.kinds, self._where("port", port.id, "kinds")))
        for connection in sorted(self.model.connections.values(), key=lambda c: c.id):
            where = self._where("connection", connection.id, "kinds")
            things.append(("the connection", connection.kinds, where))
        for label, value, where in things:
            kinds = self.kinds(value)
            for kind, required in sorted(conventions.items()):
                covered = self.has(kinds, kind)
                if covered is Answer.NO:
                    continue
                for needed in sorted(required):
                    present = self.has(kinds, needed)
                    if present is Answer.YES:
                        continue
                    certain = covered is Answer.YES and present is Answer.NO
                    self._add(
                        "G4",
                        Severity.ERROR if certain else self._possible(kinds),
                        f"by convention, kind {kind!r} goes with {needed!r}: {label} "
                        f"{'is' if covered is Answer.YES else 'may be'} {kind!r} and "
                        f"{'is not' if present is Answer.NO else 'may not be'} {needed!r}",
                        where,
                    )

    def _lists(self) -> None:
        """S8: an `affected_by` list for a kind its port can't carry."""
        for port in sorted(self.model.ports.values(), key=lambda p: p.id):
            kinds = self.kinds(port.kinds)
            for kind in sorted(port.affected_by):
                if self.has(kinds, kind) is Answer.NO:
                    self._add(
                        "S8",
                        Severity.WARNING,
                        f"lists what affects it along kind {kind!r}, which the port can't carry",
                        self._where("port", port.id, f"affected_by.{kind}"),
                    )

