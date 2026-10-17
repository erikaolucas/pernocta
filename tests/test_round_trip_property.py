"""Property: any valid records survive emit → parse → emit unchanged (rules C1–C10)."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import cast

from hypothesis import given, settings
from hypothesis import strategies as st

from pernocta.model import Basis, Connection, Element, Interval, Port
from pernocta.model.ids import ALPHABET
from pernocta.model.names import REGISTRY_NAME, SNAKE_NAME
from pernocta.store.files import emit_file, parse_file
from pernocta.store.specs import CONNECTION, ELEMENT, PORT, RecordSpec

text = st.text(alphabet=st.characters(exclude_categories=["Cs"]), min_size=1, max_size=30)
snake = st.from_regex(SNAKE_NAME, fullmatch=True)
registry = st.from_regex(REGISTRY_NAME, fullmatch=True)
basis: st.SearchStrategy[Basis | None] = st.none() | st.sampled_from(
    cast(list[Basis], ["open", "external"])
)


def ids(prefix: str) -> st.SearchStrategy[str]:
    return st.text(alphabet=ALPHABET, min_size=8, max_size=8).map(lambda body: f"{prefix}-{body}")


@st.composite
def intervals(draw: st.DrawFn) -> Interval:
    must = draw(st.none() | text)
    may = draw(st.none() | text | st.just(must))
    return Interval(must=must, may=may, basis=draw(basis))


non_top = intervals().filter(lambda i: not i.is_top)
attr_values = (
    text
    | st.integers()
    | st.booleans()
    | st.floats(allow_nan=False, allow_infinity=False)
    | non_top
)
attrs = st.dictionaries(text, attr_values, max_size=3)
bindings = st.one_of(
    st.lists(snake, min_size=1, max_size=3).map(lambda parts: "path:" + "/".join(parts)),
    st.tuples(registry.filter(lambda s: s != "path"), text).map(
        lambda pair: f"{pair[0]}:{pair[1]}"
    ),
)
requirement_refs = st.tuples(ids("R"), st.none() | snake).map(
    lambda p: p[0] if p[1] is None else f"{p[0]}#{p[1]}"
)

elements = st.builds(
    Element,
    id=ids("E"),
    name=snake,
    kind=registry,
    parent=st.none() | ids("E"),
    language=st.none() | registry,
    language_version=intervals(),
    version=intervals(),
    phases=st.frozensets(st.sampled_from(["build", "load", "run"])),
    binds=st.frozensets(bindings, max_size=3),
    satisfies=st.frozensets(requirement_refs, max_size=3),
    attrs=attrs,
)
ports = st.builds(
    Port,
    id=ids("P"),
    element=ids("E"),
    name=snake,
    protocol=intervals(),
    role=intervals(),
    sends=intervals(),
    accepts=intervals(),
    attrs=attrs,
)
connections = st.builds(
    Connection,
    id=ids("C"),
    from_port=ids("P"),
    to_port=ids("P"),
    protocol=intervals(),
    phase=st.none() | st.sampled_from(["build", "load", "run"]),
    carries=st.dictionaries(registry, non_top, max_size=3),
    attrs=attrs,
)


def _canonical(record: object) -> object:
    """What a record means once emitted: phases {all three} and ⊤ dotted entries are omitted."""
    if isinstance(record, Element) and record.phases == frozenset({"build", "load", "run"}):
        return dataclasses.replace(record, phases=frozenset())
    return record


def _round_trip(spec: RecordSpec, records: list[object]) -> None:
    unique = list({getattr(r, spec.key): r for r in records}.values())
    first = emit_file(spec, unique)
    parsed, problems = parse_file(spec, first, Path("model") / f"{spec.stem}.toml")
    assert problems == []
    assert {getattr(p.record, spec.key): p.record for p in parsed} == {
        getattr(r, spec.key): _canonical(r) for r in unique
    }
    assert emit_file(spec, [p.record for p in parsed]) == first


@settings(max_examples=200)
@given(st.lists(elements, max_size=4))
def test_elements_round_trip(records: list[object]) -> None:
    _round_trip(ELEMENT, records)


@settings(max_examples=200)
@given(st.lists(ports, max_size=4))
def test_ports_round_trip(records: list[object]) -> None:
    _round_trip(PORT, records)


@settings(max_examples=200)
@given(st.lists(connections, max_size=4))
def test_connections_round_trip(records: list[object]) -> None:
    _round_trip(CONNECTION, records)
