"""Property: any valid records survive emit → parse → emit unchanged (rules C1–C10)."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import cast

from hypothesis import given, settings
from hypothesis import strategies as st

from pernocta.model import (
    CAPABILITIES,
    LIFECYCLE,
    AttrDecl,
    Basis,
    Connection,
    DomainDef,
    Element,
    Instance,
    Interval,
    Invariant,
    Kind,
    NameSet,
    Port,
    TemplateEntry,
)
from pernocta.model.ids import ALPHABET
from pernocta.model.names import REGISTRY_NAME, SNAKE_NAME
from pernocta.store.files import emit_file, parse_file
from pernocta.store.specs import (
    CONNECTION,
    DOMAIN,
    ELEMENT,
    INSTANCE,
    INVARIANT,
    KIND,
    PORT,
    RecordSpec,
)
from pernocta.vocabulary import PROJECT

text = st.text(alphabet=st.characters(exclude_categories=["Cs"]), min_size=1, max_size=30)
snake = st.from_regex(SNAKE_NAME, fullmatch=True)
registry = st.from_regex(REGISTRY_NAME, fullmatch=True)
basis: st.SearchStrategy[Basis | None] = st.none() | st.sampled_from(
    cast(list[Basis], ["open", "external"])
)


def ids(prefix: str) -> st.SearchStrategy[str]:
    return st.text(alphabet=ALPHABET, min_size=8, max_size=8).map(lambda body: f"{prefix}-{body}")


@st.composite
def intervals(draw: st.DrawFn, bound: st.SearchStrategy[str] = text) -> Interval:
    must = draw(st.none() | bound)
    may = draw(st.none() | bound | st.just(must))
    return Interval(must=must, may=may, basis=draw(basis))


# Bounds as each interval field accepts them (record-format §2.3).
version_text = st.text(alphabet="0123456789.<>=~^* ", max_size=8).map(lambda t: "1" + t)
version_values = st.tuples(registry, version_text).map(lambda p: f"{p[0]}:{p[1]}")
type_exprs = st.sampled_from(
    ["any", "nothing", "custom.t", "a | b", "a & b", "custom.t*", "{a, b}", "x:@p.json#/y"]
)


non_top = intervals().filter(lambda i: not i.is_top)
attr_values = (
    text
    | st.integers()
    | st.booleans()
    | st.floats(allow_nan=False, allow_infinity=False)
    | non_top
)
attrs = st.dictionaries(text, attr_values, max_size=3)


def templates(prefix: str) -> st.SearchStrategy[frozenset[TemplateEntry]]:
    """Template entries (ADR 0026 §2): a template record and an instance."""
    of = st.tuples(snake, ids(prefix)).map(lambda p: f"{p[0]}:{p[1]}")
    return st.frozensets(st.builds(TemplateEntry, of=of, instance=ids("T")), max_size=3)


bindings = st.one_of(
    st.lists(snake, min_size=1, max_size=3).map(lambda parts: "path:" + "/".join(parts)),
    st.tuples(registry.filter(lambda s: s != "path"), text).map(
        lambda pair: f"{pair[0]}:{pair[1]}"
    ),
)
requirement_refs = st.tuples(ids("R"), st.none() | snake).map(
    lambda p: p[0] if p[1] is None else f"{p[0]}#{p[1]}"
)

names = st.frozensets(registry, max_size=3)


@st.composite
def name_sets(draw: st.DrawFn) -> NameSet:
    must = draw(names)
    may = draw(st.none() | names.map(lambda extra: must | extra))
    return NameSet(must, may, draw(basis))


elements = st.builds(
    Element,
    id=ids("E"),
    name=snake,
    kinds=name_sets(),
    parent=st.none() | ids("E"),
    lifecycle_status=st.none() | st.sampled_from(LIFECYCLE),
    language=st.none() | registry,
    language_version=intervals(version_values),
    version=intervals(version_values),
    phases=st.frozensets(st.sampled_from(["build", "load", "run"])),
    binds=st.frozensets(bindings, max_size=3),
    satisfies=st.frozensets(requirement_refs, max_size=3),
    templates=templates("E"),
    attrs=attrs,
)
affecting = st.dictionaries(
    registry, st.frozensets(ids("P") | st.just("unmodelled"), max_size=3), max_size=3
)

ports = st.builds(
    Port,
    id=ids("P"),
    element=ids("E"),
    name=snake,
    direction=st.sampled_from(["produces", "consumes"]),
    kinds=name_sets(),
    type=intervals(type_exprs),
    templates=templates("P"),
    affected_by=affecting,
    attrs=attrs,
)
connections = st.builds(
    Connection,
    id=ids("C"),
    from_port=ids("P"),
    to_port=ids("P"),
    kinds=name_sets(),
    type=intervals(type_exprs),
    phase=st.none() | st.sampled_from(["build", "load", "run"]),
    templates=templates("C"),
    attrs=attrs,
)


references = st.frozensets(ids("E") | ids("P"), min_size=1, max_size=3)
invariants = st.one_of(
    st.builds(
        Invariant,
        id=ids("I"),
        kind=registry,
        shape=st.just("no_path"),
        from_refs=references,
        to_refs=references,
        unless_through=st.frozensets(ids("E") | ids("P"), max_size=2),
        satisfies=st.frozensets(requirement_refs, max_size=3),
        templates=templates("I"),
    ),
    st.builds(
        Invariant,
        id=ids("I"),
        kind=registry,
        shape=st.just("no_cycle"),
        within=references,
        satisfies=st.frozensets(requirement_refs, max_size=3),
    ),
)

kinds = st.builds(
    Kind,
    name=registry.map(lambda name: f"{PROJECT}.{name}"),
    applies_to=st.frozensets(st.sampled_from(["element", "connection"])),
    refines=names,
    includes=names,
    icon=st.none() | snake.map(lambda name: f"icons/{name}.svg"),
    description=st.none() | text,
    attrs=st.dictionaries(
        registry,
        st.builds(AttrDecl, type=type_exprs, default=st.none() | attr_values),
        max_size=3,
    ),
)
domains = st.builds(
    DomainDef,
    name=st.just("pk") | registry.map(lambda name: f"pk.{name}"),
    capabilities=st.frozensets(st.sampled_from(CAPABILITIES), min_size=1).filter(
        lambda caps: (
            ("type_source" not in caps or "set" in caps)  # type sources need a set
            and ("edges" not in caps or "binding" in caps)
        )  # edges name bindings' symbols
    ),
    grammars=st.frozensets(st.sampled_from(["python", "tsx", "typescript"]), max_size=2),
    description=st.none() | text,
)


def _canonical(record: object) -> object:
    """What a record means once emitted: phases {all three} and ⊤ dotted entries are omitted."""
    if isinstance(record, Element) and record.phases == frozenset({"build", "load", "run"}):
        return dataclasses.replace(record, phases=frozenset())
    return record


def _round_trip(spec: RecordSpec, records: list[object], owner: str = PROJECT) -> None:
    unique = list({getattr(r, spec.key): r for r in records}.values())
    first = emit_file(spec, unique)
    parsed, problems = parse_file(spec, first, Path("model") / f"{spec.stem}.toml", owner)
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


@settings(max_examples=200)
@given(st.lists(invariants, max_size=4))
def test_invariants_round_trip(records: list[object]) -> None:
    _round_trip(INVARIANT, records)


instances = st.builds(
    Instance,
    id=ids("T"),
    template=st.tuples(snake, snake).map(lambda p: f"{p[0]}:{p[1]}"),
)


@settings(max_examples=100)
@given(st.lists(instances, max_size=4))
def test_instances_round_trip(records: list[object]) -> None:
    _round_trip(INSTANCE, records)


def test_empty_affected_by_is_kept_and_differs_from_absent() -> None:
    constant = Port(
        "P-AAAAAAAA", "E-AAAAAAAA", "out", "produces", affected_by={"data": frozenset()}
    )
    unknown = Port("P-BBBBBBBB", "E-AAAAAAAA", "other", "produces")
    text = emit_file(PORT, [constant, unknown])
    assert text.count("affected_by") == 1
    assert "affected_by.data = []\n" in text
    parsed, problems = parse_file(PORT, text, Path("model") / "ports.toml")
    assert problems == []
    assert [p.record for p in parsed] == [constant, unknown]


@settings(max_examples=200)
@given(st.lists(kinds, max_size=4))
def test_kinds_round_trip(records: list[object]) -> None:
    _round_trip(KIND, records)


@settings(max_examples=200)
@given(st.lists(domains, max_size=4))
def test_domains_round_trip(records: list[object]) -> None:
    _round_trip(DOMAIN, records, owner="pk")
