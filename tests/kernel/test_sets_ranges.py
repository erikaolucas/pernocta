"""Range sets, checked against brute-force membership on a dense sample of points."""

from __future__ import annotations

from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pernocta.sets import Answer, KeyScheme, RangeDomain
from pernocta.sets.ranges import Bound, Ranges, Span, normalize


class Integers(KeyScheme[int]):
    def parse_key(self, text: str) -> int:
        return int(text)

    def render_key(self, key: int) -> str:
        return str(key)


class Dotted(KeyScheme[tuple[int, ...]]):
    """A toy version scheme: dotted integers, compared numerically."""

    def parse_key(self, text: str) -> tuple[int, ...]:
        return tuple(int(part) for part in text.split("."))

    def render_key(self, key: tuple[int, ...]) -> str:
        return ".".join(str(part) for part in key)


INTS = RangeDomain("ints", Integers())
VERSIONS = RangeDomain("versions", Dotted())

# Endpoints lie in [-5, 5]; samples every half-step in [-6, 6] see every open/closed difference.
SAMPLES = [Fraction(k, 2) for k in range(-12, 13)]

bounds = st.none() | st.builds(Bound[int], st.integers(-5, 5), st.booleans())
spans = st.builds(Span[int], bounds, bounds)
range_sets = st.lists(spans, max_size=4).map(normalize)


def members(value: Ranges[int]) -> frozenset[Fraction]:
    def inside(span: Span[int], point: Fraction) -> bool:
        low_ok = (
            span.low is None
            or span.low.key < point
            or (span.low.key == point and span.low.inclusive)
        )
        high_ok = (
            span.high is None
            or point < span.high.key
            or (span.high.key == point and span.high.inclusive)
        )
        return low_ok and high_ok

    return frozenset(p for p in SAMPLES if any(inside(s, p) for s in value))


@given(range_sets, range_sets)
def test_operations_match_membership(a: Ranges[int], b: Ranges[int]) -> None:
    assert members(INTS.meet(a, b)) == members(a) & members(b)
    assert members(INTS.join(a, b)) == members(a) | members(b)
    assert members(INTS.complement(a)) == frozenset(SAMPLES) - members(a)
    assert (INTS.leq(a, b) is Answer.YES) == (members(a) <= members(b))
    assert (INTS.is_empty(a) is Answer.YES) == (not members(a))


@given(range_sets, range_sets)
def test_normal_form_is_unique(a: Ranges[int], b: Ranges[int]) -> None:
    assert (members(a) == members(b)) == (a == b)


@given(range_sets)
def test_text_round_trip(value: Ranges[int]) -> None:
    assert INTS.parse(INTS.render(value)) == value


def test_version_examples() -> None:
    declared = VERSIONS.parse(">=3.10")
    bound = VERSIONS.parse(">=3.12")
    assert VERSIONS.leq(bound, declared) is Answer.YES
    assert VERSIONS.leq(declared, bound) is Answer.NO
    assert VERSIONS.witness(declared, bound) == ">=3.10 <3.12"
    usgs = VERSIONS.parse(">=2.0.0 <3.0.0")
    assert VERSIONS.leq(VERSIONS.parse("2.8.1"), usgs) is Answer.YES
    assert VERSIONS.render(VERSIONS.parse(">=1 <2 || ==4 || >=1.5 <3")) == ">=1 <3 || ==4"
    assert VERSIONS.render(VERSIONS.parse("!=2")) == "<2 || >2"


def test_parse_errors() -> None:
    with pytest.raises(ValueError):
        VERSIONS.parse(">=x")
    with pytest.raises(ValueError, match="empty clause"):
        VERSIONS.parse(">=1 ||")
