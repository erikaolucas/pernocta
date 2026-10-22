"""Finite posets: subsets of a finite universe of names ordered by `refines`.

A name stands for itself and everything that refines it, so `component` includes
`custom.repository` when `custom.repository` refines `component`. Values are always
down-closed sets, which makes meet and join plain intersection and union.

Text syntax: `*` (everything), `nothing`, or names joined by ` | `.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from pernocta.sets.domain import Domain
from pernocta.sets.hierarchy import Hierarchy
from pernocta.sets.logic import Answer

Value = frozenset[str]


class FinitePoset(Domain[Value]):
    def __init__(self, id: str, refines: Mapping[str, Iterable[str]]) -> None:
        """`refines` maps each name to the names it refines (its parents)."""
        self.id = id
        self.hierarchy = Hierarchy(refines)
        universe = self.hierarchy.names
        for name in sorted(universe):
            if self.hierarchy.cyclic(name):
                raise ValueError(f"{self.id}: `refines` cycle through {name!r}")
        self._down = {name: self.hierarchy.descendants(name) for name in universe}
        self._universe = universe

    @property
    def names(self) -> frozenset[str]:
        return self._universe

    def down(self, name: str) -> Value:
        """The value a single name stands for: itself and everything that refines it."""
        return self._down[name]

    def top(self) -> Value:
        return self._universe

    def bottom(self) -> Value:
        return frozenset()

    def meet(self, a: Value, b: Value) -> Value:
        return a & b

    def join(self, a: Value, b: Value) -> Value:
        return a | b

    def leq(self, a: Value, b: Value) -> Answer:
        return Answer.of(a <= b)

    def is_empty(self, a: Value) -> Answer:
        return Answer.of(not a)

    def atoms(self, value: Value) -> list[Value] | None:
        """Single names, when every member is a leaf (so each singleton is itself a value)."""
        if any(len(self._down[name]) != 1 for name in value):
            return None
        return [frozenset({name}) for name in sorted(value)]

    def witness(self, a: Value, b: Value) -> str | None:
        outside = a - b
        return min(outside) if outside else None

    def parse(self, text: str) -> Value:
        text = text.strip()
        if text == "*":
            return self.top()
        if text == "nothing":
            return self.bottom()
        value: set[str] = set()
        for part in text.split("|"):
            name = part.strip()
            if name not in self._down:
                raise ValueError(f"{self.id}: unknown name {name!r}")
            value |= self._down[name]
        return frozenset(value)

    def render(self, value: Value) -> str:
        if value == self._universe:
            return "*"
        if not value:
            return "nothing"
        maximal = [n for n in value if not any(n in self._down[m] and m != n for m in value)]
        return " | ".join(sorted(maximal))
