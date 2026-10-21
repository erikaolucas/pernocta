"""The domain interface (partial-knowledge §3). Packs implement it; the core ships two."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from pernocta.sets.logic import Answer


class DomainFailure(Exception):
    """A domain's implementation failed: pack code raised, or returned the wrong thing.

    The engine turns it into an unknown answer with this message as the reason, so a pack's
    bug never stops a check (ADR 0014 §7).
    """


class Domain[T](ABC):
    """A family of sets with lattice operations. Values are immutable and hashable.

    `leq` and `is_empty` may answer UNKNOWN when a question is undecidable for the domain.
    """

    id: str

    @abstractmethod
    def top(self) -> T: ...

    @abstractmethod
    def bottom(self) -> T: ...

    @abstractmethod
    def meet(self, a: T, b: T) -> T: ...

    @abstractmethod
    def join(self, a: T, b: T) -> T: ...

    @abstractmethod
    def leq(self, a: T, b: T) -> Answer: ...

    @abstractmethod
    def is_empty(self, a: T) -> Answer: ...

    @abstractmethod
    def parse(self, text: str) -> T:
        """Raise ValueError for text that isn't a value of this domain."""

    @abstractmethod
    def render(self, value: T) -> str:
        """The canonical text. `parse(render(v)) == v` must hold."""

    def witness(self, a: T, b: T) -> str | None:
        """A member (or region) of `a` outside `b`, rendered for explanations; None if unknown."""
        return None

    def atoms(self, value: T) -> list[T] | None:
        """Split a value into single-member values whose union is `value`, if the domain can.

        Lets the engine decide `v ⊑ A | B` member by member: a single member either is in
        some part of the union or isn't, so it can't straddle the parts.
        """
        return None

    def implements(self, value: T, name: str) -> Answer:
        """Whether every member of `value` belongs to the abstract type `name`.

        Packs declare this (the JSON domain: values implement `request` and `response`).
        The default is a plain NO: a domain implements nothing it hasn't declared.
        """
        return Answer.NO

    def resolve(self, root: Path, path: str, fragment: str) -> T:
        """Resolve a type reference `<domain>:@<path>#<fragment>` against a type source."""
        raise LookupError(f"domain {self.id!r} has no type sources")
