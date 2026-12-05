"""Intervals `[must, may]` over any set algebra, and the four grades (partial-knowledge §4, §5)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from pernocta.sets.domain import Domain
from pernocta.sets.logic import Answer, Verdict

if TYPE_CHECKING:  # annotations only: sets sits below the model at runtime
    from pernocta.model.records import Basis, Interval


class SetOps[T](Protocol):
    """What grading needs from a set algebra: a domain, or the type engine."""

    def top(self) -> T: ...
    def bottom(self) -> T: ...
    def meet(self, a: T, b: T) -> T: ...
    def join(self, a: T, b: T) -> T: ...
    def leq(self, a: T, b: T) -> Verdict: ...
    def is_empty(self, a: T) -> Verdict: ...
    def witness(self, a: T, b: T) -> str | None: ...


class DomainOps[T]:
    """A Domain as SetOps: plain answers become verdicts naming the domain when unknown."""

    def __init__(self, domain: Domain[T]) -> None:
        self.domain = domain
        self._reason = f"undecidable in domain {domain.id!r}"

    def top(self) -> T:
        return self.domain.top()

    def bottom(self) -> T:
        return self.domain.bottom()

    def meet(self, a: T, b: T) -> T:
        return self.domain.meet(a, b)

    def join(self, a: T, b: T) -> T:
        return self.domain.join(a, b)

    def leq(self, a: T, b: T) -> Verdict:
        return Verdict.from_answer(self.domain.leq(a, b), self._reason)

    def is_empty(self, a: T) -> Verdict:
        return Verdict.from_answer(self.domain.is_empty(a), self._reason)

    def witness(self, a: T, b: T) -> str | None:
        return self.domain.witness(a, b)


@dataclass(frozen=True, slots=True)
class Bounds[T]:
    """A model-level set: definitely `must`, at most `may` (must ⊆ may)."""

    must: T
    may: T
    basis: Basis | None = None


def bounds_from_interval[T](
    interval: Interval, parse: Callable[[str], T], ops: SetOps[T]
) -> Bounds[T]:
    """Parse a record's text interval; absent bounds become ⊥ (must) and ⊤ (may)."""
    must = ops.bottom() if interval.must is None else parse(interval.must)
    may = ops.top() if interval.may is None else parse(interval.may)
    return Bounds(must=must, may=may, basis=interval.basis)


def consistent[T](ops: SetOps[T], bounds: Bounds[T]) -> Verdict:
    """Whether `must ⊆ may` holds. NO means the declaration contradicts itself."""
    return ops.leq(bounds.must, bounds.may)


def unify[T](ops: SetOps[T], a: Bounds[T], b: Bounds[T]) -> tuple[Bounds[T], Verdict]:
    """An equality constraint: narrow `may` to the meet, widen `must` to the join.

    The verdict is NO when no concrete choice satisfies both sides (PK1): `must ⊄ may`, or
    `may` is empty.
    """
    may = ops.meet(a.may, b.may)
    must = ops.join(a.must, b.must)
    basis = a.basis if a.basis == b.basis else (a.basis or b.basis)
    verdict = ops.leq(must, may) & ~ops.is_empty(may)
    return Bounds(must=must, may=may, basis=basis), verdict


def contained[T](ops: SetOps[T], inner: Bounds[T], outer: Bounds[T]) -> Verdict:
    """Whether every set `inner` allows is one `outer` allows: `outer`'s `must` within
    `inner`'s, and `inner`'s `may` within `outer`'s (ADR 0017 §3).

    NO when the two allow no set in common: the join of the `must`s isn't within the meet of
    the `may`s. UNKNOWN otherwise, including where a question is undecidable.
    """
    within = ops.leq(outer.must, inner.must) & ops.leq(inner.may, outer.may)
    if within.yes:
        return within
    overlap = ops.leq(ops.join(inner.must, outer.must), ops.meet(inner.may, outer.may))
    if overlap.no:
        return overlap
    return Verdict(Answer.UNKNOWN, within.reasons | overlap.reasons)


class Grade(StrEnum):
    SAFE = "safe"
    POSSIBLE = "possible-mismatch"
    KNOWN = "known-mismatch"
    IMPOSSIBLE = "impossible"


@dataclass(frozen=True, slots=True)
class Graded:
    grade: Grade
    reasons: frozenset[str] = frozenset()  # why an answer was unknown, if one was
    witness: str | None = None  # a value that may (POSSIBLE) or will (KNOWN) be rejected


def grade_flow[T](ops: SetOps[T], producer: Bounds[T], consumer: Bounds[T]) -> Graded:
    """Grade values flowing from `producer` into `consumer` (partial-knowledge §5).

    | Grade | Condition |
    |---|---|
    | safe | may(P) ⊆ must(C) |
    | impossible | may(P) ∩ may(C) = ∅ |
    | known mismatch | must(P) ⊄ may(C) |
    | possible mismatch | anything else, including undecidable questions |
    """
    safe = ops.leq(producer.may, consumer.must)
    if safe.yes:
        return Graded(Grade.SAFE)
    disjoint = ops.is_empty(ops.meet(producer.may, consumer.may))
    if disjoint.yes:
        return Graded(Grade.IMPOSSIBLE, witness=ops.witness(producer.may, consumer.may))
    known = ops.leq(producer.must, consumer.may)
    if known.no:
        return Graded(Grade.KNOWN, witness=ops.witness(producer.must, consumer.may))
    reasons = safe.reasons | disjoint.reasons | known.reasons
    return Graded(Grade.POSSIBLE, reasons=reasons, witness=ops.witness(producer.may, consumer.must))
