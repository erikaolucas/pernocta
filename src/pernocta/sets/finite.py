"""Finite posets: subsets of a finite universe of names ordered by `refines`.

A name stands for itself and everything that refines it, so `component` includes
`custom.repository` when `custom.repository` refines `component`. Values are always
down-closed sets, which makes meet and join plain intersection and union.

Text syntax: `*` (everything), `nothing`, or names joined by ` | `.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping

from pernocta.sets.domain import Domain
from pernocta.sets.logic import Answer

Value = frozenset[str]


class FinitePoset(Domain[Value]):
    def __init__(self, id: str, refines: Mapping[str, Iterable[str]]) -> None:
        """`refines` maps each name to the names it refines (its parents)."""
        self.id = id
        parents = {name: frozenset(ps) for name, ps in refines.items()}
        universe = set(parents) | {p for ps in parents.values() for p in ps}
        children: defaultdict[str, set[str]] = defaultdict(set)
        for name, ps in parents.items():
            for parent in ps:
                children[parent].add(name)
        self._down: dict[str, frozenset[str]] = {}
        for name in universe:
            self._down[name] = self._descendants(name, children)
        self._universe = frozenset(universe)

    def _descendants(self, name: str, children: Mapping[str, set[str]]) -> frozenset[str]:
        seen = {name}
        stack = [name]
        while stack:
            for child in children.get(stack.pop(), ()):
                if child == name:
                    raise ValueError(f"{self.id}: `refines` cycle through {name!r}")
                if child not in seen:
                    seen.add(child)
                    stack.append(child)
        return frozenset(seen)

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
