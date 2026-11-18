"""The edges capability (pack-api.md §10, ADR 0030 §2): registering an edge scheme, and its
failures made unknown."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from pernocta.code.bindings import SourceFile
from pernocta.code.edges import EdgeScheme, Import
from pernocta.code.syntax import Position, Range
from pernocta.model.records import DomainDef
from pernocta.registry.code import GuardedEdges, Registrar
from pernocta.sets.domain import DomainFailure

WHERE = Range(Position(1, 1), Position(1, 9))


class Fixed(EdgeScheme):
    def __init__(self, name: str, found: object) -> None:
        self.id = name
        self.found = found

    def imports(self, file: SourceFile) -> Sequence[Import]:
        if isinstance(self.found, Exception):
            raise self.found
        return self.found  # type: ignore[return-value]


def _registrar(*capabilities: str) -> Registrar:
    declared = DomainDef("p.code", frozenset(capabilities))  # type: ignore[arg-type]
    return Registrar("p", {"p.code": declared})


def test_registering_edges() -> None:
    registrar = _registrar("binding", "edges")
    scheme = Fixed("p.code", [])
    registrar.edges("p.code", scheme)
    assert registrar.edge_schemes == {"p.code": scheme}
    assert registrar.provided == {"p.code": {"edges"}}
    registrar.edges("p.code", scheme)
    assert registrar.problems == ["registers 'p.code' twice"]


@pytest.mark.parametrize(
    ("capabilities", "name", "scheme", "problem"),
    [
        (("binding",), "p.code", Fixed("p.code", []), "as a edges, which domains.toml doesn't"),
        (("binding", "edges"), "p.other", Fixed("p.other", []), "which domains.toml doesn't"),
        (("binding", "edges"), "p.code", Fixed("p.wrong", []), "whose id is 'p.wrong'"),
        (("binding", "edges"), "p.code", object(), "not a EdgeScheme"),
    ],
)
def test_wrong_registrations(
    capabilities: tuple[str, ...], name: str, scheme: object, problem: str
) -> None:
    registrar = _registrar(*capabilities)
    registrar.edges(name, scheme)  # type: ignore[arg-type]
    [found] = registrar.problems
    assert problem in found
    assert not registrar.edge_schemes


def test_failures_become_unknown() -> None:
    file = SourceFile("src/a.py", b"", {})
    good = [Import("a", ("b",), "b", WHERE)]
    assert GuardedEdges(Fixed("p.code", good), "p").imports(file) == good
    with pytest.raises(LookupError):  # the file can't be read: its imports are unknown
        GuardedEdges(Fixed("p.code", LookupError("no")), "p").imports(file)
    for bad in (ValueError("bug"), [object()], [Import("a", ["b"], "b", WHERE)], "a"):  # type: ignore[arg-type]
        with pytest.raises(DomainFailure):
            GuardedEdges(Fixed("p.code", bad), "p").imports(file)
