from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pernocta.sets import Answer, FinitePoset

KINDS = FinitePoset(
    "kinds",
    {
        "unit": [],
        "component": ["unit"],
        "system": ["unit"],
        "store": ["unit"],
        "custom.repository": ["component"],
        "mutex": ["component"],
    },
)

values = st.lists(st.sampled_from(sorted(KINDS.names)), max_size=3).map(
    lambda names: KINDS.parse(" | ".join(names)) if names else KINDS.bottom()
)


def test_a_name_stands_for_its_refinements() -> None:
    assert KINDS.parse("component") == {"component", "custom.repository", "mutex"}
    assert KINDS.leq(KINDS.parse("custom.repository"), KINDS.parse("component")) is Answer.YES
    assert KINDS.leq(KINDS.parse("component"), KINDS.parse("custom.repository")) is Answer.NO
    assert KINDS.parse("unit") == KINDS.top()


def test_render() -> None:
    assert KINDS.render(KINDS.top()) == "*"
    assert KINDS.render(KINDS.bottom()) == "nothing"
    assert KINDS.render(KINDS.parse("mutex | component")) == "component"
    assert KINDS.render(KINDS.parse("store | mutex")) == "mutex | store"


def test_errors() -> None:
    with pytest.raises(ValueError, match="unknown name"):
        KINDS.parse("widget")
    with pytest.raises(ValueError, match="cycle"):
        FinitePoset("bad", {"a": ["b"], "b": ["a"]})


def test_atoms_only_for_leaves() -> None:
    assert KINDS.atoms(KINDS.parse("mutex | store")) == [{"mutex"}, {"store"}]
    assert KINDS.atoms(KINDS.parse("component")) is None


@given(values, values, values)
def test_lattice_laws(a: frozenset[str], b: frozenset[str], c: frozenset[str]) -> None:
    meet, join = KINDS.meet, KINDS.join
    assert meet(a, b) == meet(b, a) and join(a, b) == join(b, a)
    assert meet(a, meet(b, c)) == meet(meet(a, b), c)
    assert join(a, join(b, c)) == join(join(a, b), c)
    assert meet(a, a) == a and join(a, a) == a
    assert meet(a, join(a, b)) == a and join(a, meet(a, b)) == a
    assert meet(a, KINDS.top()) == a and join(a, KINDS.bottom()) == a
    is_leq = KINDS.leq(a, b) is Answer.YES
    assert is_leq == (meet(a, b) == a) == (join(a, b) == b)


@given(values)
def test_text_round_trip(value: frozenset[str]) -> None:
    assert KINDS.parse(KINDS.render(value)) == value
