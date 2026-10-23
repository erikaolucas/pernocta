"""Intervals and grades, on the worked examples of partial-knowledge.md §7."""

from __future__ import annotations

from pernocta.model import Interval
from pernocta.sets import (
    Bounds,
    DomainOps,
    FinitePoset,
    Grade,
    bounds_from_interval,
    consistent,
    contained,
    grade_flow,
    unify,
)

VALUES = FinitePoset("values", {"int": [], "float": [], "null": [], "str": []})
OPS = DomainOps(VALUES)


def b(must: str, may: str, basis: str | None = None) -> Bounds[frozenset[str]]:
    interval = Interval(must=must or None, may=may or None, basis=basis)  # type: ignore[arg-type]
    return bounds_from_interval(interval, VALUES.parse, OPS)


def exact(text: str) -> Bounds[frozenset[str]]:
    return b(text, text)


def test_absent_bounds_are_bottom_and_top() -> None:
    bounds = bounds_from_interval(Interval(), VALUES.parse, OPS)
    assert bounds.must == VALUES.bottom()
    assert bounds.may == VALUES.top()


def test_external_service_known_mismatch() -> None:
    """Example J: observed number | null, documented number | string | null; handler wants int."""
    producer = b("int | float | null", "int | float | null | str", "external")
    graded = grade_flow(OPS, producer, exact("int"))
    assert graded.grade is Grade.KNOWN
    assert graded.witness == "float"


def test_calculator_open_decision_is_possible_mismatch() -> None:
    """Example I, stage 1: the UI sends strings; the parser's input is undecided."""
    graded = grade_flow(OPS, exact("str"), b("", "str", "open"))
    assert graded.grade is Grade.POSSIBLE
    assert graded.witness == "str"


def test_safe_and_impossible() -> None:
    assert grade_flow(OPS, exact("int"), exact("int | float")).grade is Grade.SAFE
    assert grade_flow(OPS, exact("int"), exact("str")).grade is Grade.IMPOSSIBLE
    # A producer that sends nothing is trivially safe, not impossible.
    assert grade_flow(OPS, b("", "nothing"), exact("str")).grade is Grade.SAFE


def test_unify_narrows_and_detects_contradictions() -> None:
    narrowed, verdict = unify(OPS, b("", "int | float"), b("", "float | str"))
    assert verdict.yes
    assert narrowed.may == {"float"}
    _, verdict = unify(OPS, exact("int"), b("", "str"))
    assert verdict.no
    _, verdict = unify(OPS, b("", "int"), b("", "str"))
    assert verdict.no  # nothing could satisfy both ends


def test_consistency() -> None:
    assert consistent(OPS, b("int", "int | str")).yes
    assert consistent(OPS, b("int | str", "int")).no


def test_containment_of_intervals() -> None:
    # ADR 0017 §3: everything the inner interval allows, the outer allows.
    template = b("int", "int | float | null")
    assert contained(OPS, exact("int"), template).yes
    assert contained(OPS, b("int", "int | float"), template).yes
    assert contained(OPS, exact("str"), template).no  # nothing in common
    assert contained(OPS, b("", "int | str"), template).unknown_  # some members fit
    assert contained(OPS, b("", "float"), template).no  # can never include the required int
    assert contained(OPS, template, template).yes
