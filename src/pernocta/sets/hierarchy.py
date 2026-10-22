"""Named hierarchies (ADR 0015 §1): names with parents, asked about three-valued.

A hierarchy is a directed graph of names, meant to be acyclic: each name lists the names
it refines. (`includes`, a parent listing its children, is turned into the same edges by
whoever builds the hierarchy.) Payload types, element kinds, connection kinds and protocols
are all hierarchies, and all are asked the same questions here.

A name the hierarchy doesn't know, because its pack isn't available, makes answers that
depend on it unknown rather than no. A cycle, which the registry reports (K4), is walked
without looping.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping

from pernocta.sets.logic import NO, YES, Verdict


class Hierarchy:
    def __init__(
        self,
        parents: Mapping[str, Iterable[str]],
        top: str | None = None,
        known: Iterable[str] | None = None,
        what: str = "name",
    ) -> None:
        """`parents` maps names to the names they refine. `top`, if given, is a name that
        everything is (element kinds' `unit`). `known` are the names whose parents are all
        listed; by default, every name in `parents`. A name can have parents without being
        known: another kind may `include` it while its own pack is unavailable."""
        self._parents = {name: frozenset(ps) for name, ps in parents.items()}
        self._top = top
        self._known = frozenset(self._parents if known is None else known)
        self._what = what  # how a name reads in reasons: "element kind 'x' is not known"
        children: defaultdict[str, set[str]] = defaultdict(set)
        for name, ps in self._parents.items():
            for parent in ps:
                children[parent].add(name)
        self._children = {name: frozenset(cs) for name, cs in children.items()}

    @property
    def top(self) -> str | None:
        """The name everything is, if any (element kinds' `unit`)."""
        return self._top

    def knows(self, name: str) -> bool:
        return name in self._known or name == self._top

    @property
    def names(self) -> frozenset[str]:
        """Every name listed, or named as a parent."""
        return frozenset(self._parents) | frozenset(self._children)

    def parents(self, name: str) -> frozenset[str]:
        return self._parents.get(name, frozenset())

    def ancestors(self, name: str) -> frozenset[str]:
        """The name and everything it refines, transitively."""
        return self._closure(name, self._parents)

    def descendants(self, name: str) -> frozenset[str]:
        """The name and everything that refines it, transitively."""
        return self._closure(name, self._children)

    def up(self, names: Iterable[str]) -> frozenset[str]:
        """The names and everything they refine: what a thing with these kinds also is."""
        closed: set[str] = set()
        for name in names:
            closed |= self.ancestors(name)
        return frozenset(closed)

    def is_a(self, name: str, ancestor: str) -> Verdict:
        """Whether `name` is `ancestor` or refines it, transitively."""
        if name == ancestor or ancestor == self._top:
            return YES
        found = self.ancestors(name)
        if ancestor in found:
            return YES
        missing = sorted(n for n in found if not self.knows(n))
        if missing:
            return Verdict.unknown(f"{self._what} {missing[0]!r} is not known")
        return NO

    def cyclic(self, name: str) -> bool:
        """Whether `name` refines itself, through one or more steps."""
        return any(name in self.ancestors(parent) for parent in self.parents(name))

    @staticmethod
    def _closure(name: str, edges: Mapping[str, frozenset[str]]) -> frozenset[str]:
        seen = {name}
        stack = [name]
        while stack:
            for target in edges.get(stack.pop(), ()):
                if target not in seen:
                    seen.add(target)
                    stack.append(target)
        return frozenset(seen)
