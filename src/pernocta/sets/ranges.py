"""Ranges over a totally ordered key: the generic domain behind version sets.

A version-scheme plugin supplies the key (how to parse, render and order a version); this
module supplies the set algebra. The order is treated as dense: between any two different
keys there may be others (3.10 < 3.10.1 < 3.11), so an open span like (3, 4) is not empty.

Text syntax (plugins may accept more and normalise to this):
- a clause is comparators separated by spaces, all of which must hold: `>=2.0.0 <3.0.0`
- clauses are joined by ` || `: `>=3.10 <3.12 || ==3.13`
- comparators: `>=` `>` `<=` `<` `==` `!=`; a bare key means `==`
- `*` is every version, `nothing` is none
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Protocol

from pernocta.sets.domain import Domain
from pernocta.sets.logic import Answer


class Ordered(Protocol):
    def __lt__(self, other: Any, /) -> bool: ...


class KeyScheme[K: Ordered](ABC):
    """How one kind of version is read and written. Keys must be totally ordered and hashable."""

    @abstractmethod
    def parse_key(self, text: str) -> K: ...

    @abstractmethod
    def render_key(self, key: K) -> str: ...


@dataclass(frozen=True, slots=True)
class Bound[K: Ordered]:
    key: K
    inclusive: bool


@dataclass(frozen=True, slots=True)
class Span[K: Ordered]:
    """From `low` to `high`; None means unbounded on that side."""

    low: Bound[K] | None
    high: Bound[K] | None


type Ranges[K: Ordered] = tuple[Span[K], ...]


def _empty_span[K: Ordered](span: Span[K]) -> bool:
    if span.low is None or span.high is None:
        return False
    if span.low.key < span.high.key:
        return False
    if span.high.key < span.low.key:
        return True
    return not (span.low.inclusive and span.high.inclusive)


def _higher_low[K: Ordered](a: Bound[K] | None, b: Bound[K] | None) -> Bound[K] | None:
    """The more restrictive of two lower bounds."""
    if a is None:
        return b
    if b is None:
        return a
    if a.key < b.key:
        return b
    if b.key < a.key:
        return a
    return a if not a.inclusive else b


def _lower_high[K: Ordered](a: Bound[K] | None, b: Bound[K] | None) -> Bound[K] | None:
    """The more restrictive of two upper bounds."""
    if a is None:
        return b
    if b is None:
        return a
    if a.key < b.key:
        return a
    if b.key < a.key:
        return b
    return a if not a.inclusive else b


def _higher_high[K: Ordered](a: Bound[K] | None, b: Bound[K] | None) -> Bound[K] | None:
    """The less restrictive of two upper bounds (None is +∞)."""
    if a is None or b is None:
        return None
    if a.key < b.key:
        return b
    if b.key < a.key:
        return a
    return a if a.inclusive else b


def _low_order[K: Ordered](span: Span[K]) -> tuple[int, Any, int]:
    if span.low is None:
        return (0, None, 0)
    return (1, span.low.key, 0 if span.low.inclusive else 1)


def _touches[K: Ordered](high: Bound[K] | None, low: Bound[K] | None) -> bool:
    """Whether a span ending at `high` overlaps or meets a span starting at `low`."""
    if high is None or low is None:
        return True
    if low.key < high.key:
        return True
    if high.key < low.key:
        return False
    return high.inclusive or low.inclusive


def normalize[K: Ordered](spans: list[Span[K]]) -> Ranges[K]:
    """Sorted, disjoint, non-touching, non-empty spans: the unique form of a range set."""
    ordered = sorted((s for s in spans if not _empty_span(s)), key=_low_order)
    merged: list[Span[K]] = []
    for span in ordered:
        if merged and _touches(merged[-1].high, span.low):
            last = merged[-1]
            merged[-1] = Span(last.low, _higher_high(last.high, span.high))
        else:
            merged.append(span)
    return tuple(merged)


def _flip[K: Ordered](bound: Bound[K]) -> Bound[K]:
    return Bound(bound.key, not bound.inclusive)


class RangeDomain[K: Ordered](Domain[Ranges[K]]):
    def __init__(self, id: str, scheme: KeyScheme[K]) -> None:
        self.id = id
        self.scheme = scheme

    def top(self) -> Ranges[K]:
        return (Span[K](None, None),)

    def bottom(self) -> Ranges[K]:
        return ()

    def meet(self, a: Ranges[K], b: Ranges[K]) -> Ranges[K]:
        pieces = [
            Span(_higher_low(x.low, y.low), _lower_high(x.high, y.high)) for x in a for y in b
        ]
        return normalize(pieces)

    def join(self, a: Ranges[K], b: Ranges[K]) -> Ranges[K]:
        return normalize([*a, *b])

    def complement(self, a: Ranges[K]) -> Ranges[K]:
        gaps: list[Span[K]] = []
        gap_low: Bound[K] | None = None  # where the next gap starts; None is -∞
        for span in a:  # sorted and disjoint
            if span.low is not None:
                gaps.append(Span(gap_low, _flip(span.low)))
            if span.high is None:
                return normalize(gaps)
            gap_low = _flip(span.high)
        gaps.append(Span(gap_low, None))
        return normalize(gaps)

    def leq(self, a: Ranges[K], b: Ranges[K]) -> Answer:
        return Answer.of(not self.meet(a, self.complement(b)))

    def is_empty(self, a: Ranges[K]) -> Answer:
        return Answer.of(not a)

    def witness(self, a: Ranges[K], b: Ranges[K]) -> str | None:
        outside = self.meet(a, self.complement(b))
        return self.render(outside[:1]) if outside else None

    # ---- text

    def parse(self, text: str) -> Ranges[K]:
        text = text.strip()
        if text == "*":
            return self.top()
        if text == "nothing":
            return self.bottom()
        result: Ranges[K] = ()
        for clause in text.split("||"):
            tokens = clause.split()
            if not tokens:
                raise ValueError(f"{self.id}: empty clause in {text!r}")
            value = self.top()
            for token in tokens:
                value = self.meet(value, self._comparator(token))
            result = self.join(result, value)
        return result

    def _comparator(self, token: str) -> Ranges[K]:
        for operator in (">=", "<=", "==", "!=", ">", "<"):
            if token.startswith(operator):
                key = self.scheme.parse_key(token[len(operator) :])
                break
        else:
            operator, key = "==", self.scheme.parse_key(token)
        match operator:
            case ">=":
                return (Span(Bound(key, True), None),)
            case ">":
                return (Span(Bound(key, False), None),)
            case "<=":
                return (Span(None, Bound(key, True)),)
            case "<":
                return (Span(None, Bound(key, False)),)
            case "==":
                return (Span(Bound(key, True), Bound(key, True)),)
            case _:
                return (Span(None, Bound(key, False)), Span(Bound(key, False), None))

    def render(self, value: Ranges[K]) -> str:
        if not value:
            return "nothing"
        if value == self.top():
            return "*"
        return " || ".join(self._render_span(span) for span in value)

    def _render_span(self, span: Span[K]) -> str:
        key = self.scheme.render_key
        if span.low is not None and span.high is not None and span.low.key == span.high.key:
            return f"=={key(span.low.key)}"
        parts: list[str] = []
        if span.low is not None:
            parts.append(f"{'>=' if span.low.inclusive else '>'}{key(span.low.key)}")
        if span.high is not None:
            parts.append(f"{'<=' if span.high.inclusive else '<'}{key(span.high.key)}")
        return " ".join(parts)
