"""The core vocabulary (ADR 0013 §6): exactly these names, and what the kinds mean."""

from __future__ import annotations

from typing import get_args

from pernocta.model import Connection, Element, Message, Port
from pernocta.model.names import is_registry_name
from pernocta.sets.logic import Answer
from pernocta.store.specs import CONNECTION, ISOLATION, PORT
from pernocta.types import parse_type
from pernocta.types.ast import ANY, NOTHING, Named, render
from pernocta.vocabulary import (
    CONNECTION_KINDS,
    CORE_NAMES,
    ISOLATION_KINDS,
    RESERVED_OWNERS,
    UNIT,
    UNKNOWN,
    ConnectionKind,
    IsolationKind,
    causes,
    kinds_fit,
)


def test_the_core_defines_these_names_and_nothing_else() -> None:
    assert {"any", "nothing", "trigger", "data", "unknown", "unit", "unmodelled"} == CORE_NAMES
    assert all(is_registry_name(name) and "." not in name for name in CORE_NAMES)
    assert CORE_NAMES | {"custom", "path"} == RESERVED_OWNERS


def test_kind_types_match_the_tuples() -> None:
    assert get_args(ConnectionKind) == CONNECTION_KINDS
    assert get_args(IsolationKind) == ISOLATION_KINDS
    assert UNKNOWN not in ISOLATION_KINDS  # an isolation always names a decided graph


def test_defaults_come_from_the_vocabulary() -> None:
    assert Element("E-AAAAAAAA", "a").kind == UNIT
    assert Port("P-AAAAAAAA", "E-AAAAAAAA", "p", "produces").kind == UNKNOWN
    assert Connection("C-AAAAAAAA", "P-AAAAAAAA", "P-BBBBBBBB").kind == UNKNOWN
    assert Message("m", "a", "b", True, "nothing").kind == UNKNOWN
    for spec in (PORT, CONNECTION):
        [kind] = [f for f in spec.fields if f.key == "kind"]
        assert kind.default == UNKNOWN
    [isolation_kind] = [f for f in ISOLATION.fields if f.key == "kind"]
    assert isolation_kind.required


def test_type_keywords() -> None:
    assert parse_type("any") == ANY
    assert parse_type("nothing") == NOTHING
    assert (render(ANY), render(NOTHING)) == ("any", "nothing")
    assert parse_type("custom.any") == Named("custom.any")  # only the bare word is a keyword


def test_kinds_fit() -> None:
    answers = {(a, b): kinds_fit(a, b).answer for a in CONNECTION_KINDS for b in CONNECTION_KINDS}
    assert answers == {
        ("trigger", "trigger"): Answer.YES,
        ("trigger", "data"): Answer.NO,
        ("trigger", "unknown"): Answer.UNKNOWN,
        ("data", "trigger"): Answer.NO,
        ("data", "data"): Answer.YES,
        ("data", "unknown"): Answer.UNKNOWN,
        ("unknown", "trigger"): Answer.UNKNOWN,
        ("unknown", "data"): Answer.UNKNOWN,
        ("unknown", "unknown"): Answer.UNKNOWN,  # two undecided kinds may still differ
    }
    assert kinds_fit("unknown", "data").reasons == {"connection kind not decided"}


def test_only_triggers_cause() -> None:
    assert causes("trigger").yes
    assert causes("data").no
    assert causes("unknown").unknown_
