"""Sets of names in a hierarchy (ADR 0015 §2): what a thing is, closed world.

A value is the set of kinds a thing has, closed upwards: an interrupt is also a wait and a
trigger, so a value holding `interrupt` holds them too. `None` is ⊤, every name, including
names not defined yet. Values are ordered by inclusion, and unlike payload types they are
closed world: a set holds its names and no others. That is what lets a check prove that a
connection is *not* a trigger.

A name the hierarchy doesn't know (its pack isn't available) may have parents nobody can
see, so answers that depend on them are unknown.

Text: `*`, `nothing`, or names separated by `, `.

**Within a bound.** Where one record's kinds bound another's (a port's bound its
connections', a template's its images'), the bounded interval must lie within the bound's,
by the same inclusion (ADR 0015 §2, ADR 0017 §4): `must` is the meaning a thing has at
least, `may` the meaning it has at most. A kind more specific than the bound's upper side
adds meaning the bound doesn't allow, so it lies outside. See `within`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from pernocta.sets.domain import Domain
from pernocta.sets.hierarchy import Hierarchy
from pernocta.sets.logic import Answer

type Names = frozenset[str] | None  # None: every name


@dataclass(frozen=True)
class Fit:
    """Whether a thing's kinds lie within a bound, and the kinds that decide it."""

    answer: Answer  # YES: for every set of kinds the thing may have; NO: for none
    outside: tuple[str, ...] = ()  # its most specific kinds that are (NO) or may be outside
    missing: tuple[str, ...] = ()  # kinds the bound requires that it lacks, or may lack


class NameSets(Domain[Names]):
    def __init__(self, id: str, hierarchy: Hierarchy) -> None:
        self.id = id
        self.hierarchy = hierarchy

    def close(self, names: Iterable[str]) -> frozenset[str]:
        """The names and everything they are."""
        return self.hierarchy.up(names)

    def _hides(self, value: frozenset[str]) -> bool:
        """Whether some name in a value may have parents the hierarchy can't see."""
        return any(not self.hierarchy.knows(name) for name in value)

    def top(self) -> Names:
        return None

    def bottom(self) -> Names:
        return frozenset()

    def meet(self, a: Names, b: Names) -> Names:
        if a is None:
            return b
        return a if b is None else a & b

    def join(self, a: Names, b: Names) -> Names:
        return None if a is None or b is None else a | b

    def leq(self, a: Names, b: Names) -> Answer:
        if b is None:
            return Answer.YES
        if a is None:
            return Answer.NO
        if a <= b:
            # Any hidden parents of a's names are hidden parents of b's names too.
            return Answer.YES
        return Answer.UNKNOWN if self._hides(b) else Answer.NO

    def is_empty(self, a: Names) -> Answer:
        return Answer.of(a == frozenset())

    def parse(self, text: str) -> Names:
        if text == "*":
            return None
        if text == "nothing":
            return frozenset()
        names = [name.strip() for name in text.split(",")]
        if not all(names):
            raise ValueError(f"not a set of names: {text!r}")
        return self.close(names)

    def render(self, value: Names) -> str:
        if value is None:
            return "*"
        return ", ".join(sorted(value)) if value else "nothing"

    def witness(self, a: Names, b: Names) -> str | None:
        if a is None or b is None:
            return None
        outside = sorted(a - b)
        return outside[0] if outside else None

    def has(self, value: Names, name: str) -> Answer:
        """Whether a thing with these kinds has kind `name`: as `must`, it definitely does;
        as `may`, it possibly does. Here: is `name` in the value?"""
        if value is None or name in value:
            return Answer.YES
        return Answer.UNKNOWN if self._hides(value) else Answer.NO

    # ---- within a bound (ADR 0017 §4)

    def within(
        self, must: frozenset[str], may: Names, bound_must: frozenset[str], bound_may: Names
    ) -> Fit:
        """Whether a thing with kinds `[must, may]` lies within the bound
        `[bound_must, bound_may]`: whether every set of kinds the thing may have includes
        the bound's `must` and is included in its `may`, both closed upwards.

        YES if that holds for every such set, NO if for none (the intervals are disjoint),
        UNKNOWN otherwise, or where names the hierarchy doesn't know leave it open.
        """
        have = self._up(must)
        can = None if may is None else self._up(may)
        need = self._up(bound_must)
        allowed = None if bound_may is None else self._up(bound_may)
        lacks, lacks_definitely = self._split(need - have, can)
        # The least the thing can be while having what the bound requires.
        outside, outside_definitely = (
            ([], []) if allowed is None else self._split((have | need) - allowed, allowed)
        )
        if lacks_definitely or outside_definitely:
            return Fit(
                Answer.NO,
                tuple(sorted(self._specific(frozenset(outside_definitely)))),
                tuple(lacks_definitely),
            )
        doubtful = set(outside)
        if allowed is not None and can is not None:
            doubtful |= {name for name in can if self.has(allowed, name) is not Answer.YES}
        settled = allowed is None or (can is not None and not doubtful)
        if not lacks and settled:
            return Fit(Answer.YES)
        return Fit(Answer.UNKNOWN, tuple(sorted(self._specific(frozenset(doubtful)))), tuple(lacks))

    def _split(
        self, names: Iterable[str], value: frozenset[str] | None
    ) -> tuple[list[str], list[str]]:
        """Splits names a thing doesn't definitely meet into those `value` may hold and
        those it can't."""
        maybe: list[str] = []
        not_at_all: list[str] = []
        for name in sorted(names):
            (not_at_all if self.has(value, name) is Answer.NO else maybe).append(name)
        return maybe, not_at_all

    def _up(self, names: Iterable[str]) -> frozenset[str]:
        """The closure, with the hierarchy's top, which everything is."""
        closed = self.hierarchy.up(names)
        top = self.hierarchy.top
        return closed if top is None else closed | {top}

    def _specific(self, names: frozenset[str]) -> frozenset[str]:
        """The most specific names: those that aren't an ancestor of another."""
        return frozenset(
            n for n in names if not any(n != m and n in self._up((m,)) for m in names)
        )
