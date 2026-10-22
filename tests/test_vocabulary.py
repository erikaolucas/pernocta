"""The core vocabulary (ADR 0013 §6, ADR 0015 §4): exactly these names."""

from __future__ import annotations

from pernocta.model import ANY_NAMES, Connection, Element, Message, NameSet, Port
from pernocta.model.names import is_registry_name
from pernocta.store.specs import CONNECTION, ELEMENT, INVARIANT, PORT
from pernocta.types import parse_type
from pernocta.types.ast import ANY, NOTHING, Named, render
from pernocta.vocabulary import (
    CONNECTION_KINDS,
    CORE_NAMES,
    KIND_SORTS,
    RESERVED_OWNERS,
)


def test_the_core_defines_these_names_and_nothing_else() -> None:
    assert {"any", "nothing", "trigger", "data", "unit", "unmodelled"} == CORE_NAMES
    assert all(is_registry_name(name) and "." not in name for name in CORE_NAMES)
    assert CORE_NAMES | {"custom", "path"} == RESERVED_OWNERS
    assert CONNECTION_KINDS == ("trigger", "data")
    assert KIND_SORTS == ("element", "connection")


def test_defaults_come_from_the_vocabulary() -> None:
    # Absent kinds are [∅, ⊤]: nothing known, anything possible (ADR 0015 §3). Every
    # element is a `unit` whatever its kinds say (ADR 0017 §4).
    assert Element("E-AAAAAAAA", "a").kinds == ANY_NAMES
    assert Port("P-AAAAAAAA", "E-AAAAAAAA", "p", "produces").kinds == ANY_NAMES
    assert Connection("C-AAAAAAAA", "P-AAAAAAAA", "P-BBBBBBBB").kinds.is_top
    assert Message("a", "b").kinds == frozenset()  # a message requires no kinds by default
    for spec in (ELEMENT, PORT, CONNECTION):
        [kinds] = [f for f in spec.fields if f.key == "kinds"]
        assert kinds.default == ANY_NAMES
    [kind] = [f for f in INVARIANT.fields if f.key == "kind"]
    assert kind.required  # an invariant always names one graph


def test_name_sets() -> None:
    both = NameSet.exactly("trigger", "data")
    assert both.exact == {"data", "trigger"}
    assert not both.is_top
    perhaps = NameSet(frozenset({"data"}), frozenset({"data", "trigger"}))
    assert perhaps.exact is None


def test_type_keywords() -> None:
    assert parse_type("any") == ANY
    assert parse_type("nothing") == NOTHING
    assert (render(ANY), render(NOTHING)) == ("any", "nothing")
    assert parse_type("custom.any") == Named("custom.any")  # only the bare word is a keyword
