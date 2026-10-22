"""Sets of names in a hierarchy (ADR 0015 §2): what a thing is, closed world.

A value is the set of kinds a thing has, closed upwards: an interrupt is also a wait and a
trigger, so a value holding `interrupt` holds them too. `None` is ⊤, every name, including
names not defined yet. Values are ordered by inclusion, and unlike payload types they are
closed world: a set holds its names and no others. That is what lets a check prove that a
connection is *not* a trigger.

A name the hierarchy doesn't know (its pack isn't available) may have parents nobody can
see, so answers that depend on them are unknown.

Text: `*`, `nothing`, or names separated by `, `.
"""

from __future__ import annotations

from collections.abc import Iterable

from pernocta.sets.domain import Domain
from pernocta.sets.hierarchy import Hierarchy
from pernocta.sets.logic import Answer

type Names = frozenset[str] | None  # None: every name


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
