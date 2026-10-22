"""Kinds within a bound (ADR 0017 §4), checked against the definition by enumeration."""

from __future__ import annotations

from collections.abc import Iterable
from itertools import combinations

from hypothesis import given, settings
from hypothesis import strategies as st

from pernocta.sets.hierarchy import Hierarchy
from pernocta.sets.logic import Answer
from pernocta.sets.names import NameSets

NAMES = [f"k{i}" for i in range(6)]
TOP = "top"


@st.composite
def hierarchies(draw: st.DrawFn) -> NameSets:
    """A random acyclic hierarchy: each name refines some earlier ones; maybe with a top."""
    parents: dict[str, frozenset[str]] = {
        name: draw(st.frozensets(st.sampled_from(NAMES[:i]), max_size=2)) if i else frozenset()
        for i, name in enumerate(NAMES)
    }
    top = draw(st.none() | st.just(TOP))
    return NameSets("kinds", Hierarchy(parents, top=top))


def _up(domain: NameSets, names: Iterable[str]) -> frozenset[str]:
    closed = domain.hierarchy.up(names)
    top = domain.hierarchy.top
    return closed if top is None else closed | {top}


def _values(domain: NameSets, must: frozenset[str], may: frozenset[str]) -> list[frozenset[str]]:
    """Every set of kinds, closed upwards, between `must` and `may`."""
    low, high = _up(domain, must), _up(domain, may)
    extra = sorted(high - low)
    found: set[frozenset[str]] = set()
    for size in range(len(extra) + 1):
        for chosen in combinations(extra, size):
            found.add(_up(domain, low | frozenset(chosen)))
    return [value for value in found if value <= high]


def _within(
    domain: NameSets, kinds: frozenset[str], bound_must: frozenset[str], bound_may: frozenset[str]
) -> bool:
    """The definition: the bound's `must` is included, and its `may` includes the rest."""
    return _up(domain, bound_must) <= kinds <= _up(domain, bound_may)


@st.composite
def intervals(draw: st.DrawFn) -> tuple[frozenset[str], frozenset[str]]:
    may = draw(st.frozensets(st.sampled_from(NAMES), max_size=3))
    must: frozenset[str] = (
        draw(st.frozensets(st.sampled_from(sorted(may)), max_size=2)) if may else frozenset()
    )
    return must, may


@settings(max_examples=300, deadline=None)
@given(hierarchies(), intervals(), intervals())
def test_within_agrees_with_the_definition(
    domain: NameSets,
    thing: tuple[frozenset[str], frozenset[str]],
    bound: tuple[frozenset[str], frozenset[str]],
) -> None:
    results = [_within(domain, k, *bound) for k in _values(domain, *thing)]
    expected = Answer.YES if all(results) else Answer.NO if not any(results) else Answer.UNKNOWN
    assert domain.within(*thing, *bound).answer is expected


@settings(max_examples=300, deadline=None)
@given(hierarchies(), intervals())
def test_an_interval_lies_within_itself(
    domain: NameSets, x: tuple[frozenset[str], frozenset[str]]
) -> None:
    assert domain.within(*x, *x).answer is Answer.YES


@settings(max_examples=300, deadline=None)
@given(hierarchies(), intervals(), intervals(), intervals())
def test_lying_within_is_transitive(
    domain: NameSets,
    x: tuple[frozenset[str], frozenset[str]],
    t: tuple[frozenset[str], frozenset[str]],
    m: tuple[frozenset[str], frozenset[str]],
) -> None:
    if domain.within(*x, *t).answer is Answer.YES and domain.within(*t, *m).answer is Answer.YES:
        assert domain.within(*x, *m).answer is Answer.YES
