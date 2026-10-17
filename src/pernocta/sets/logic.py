"""Three-valued answers (P14): yes, no, or unknown, with the reasons for unknown."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum


class Answer(Enum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"

    @staticmethod
    def of(value: bool) -> Answer:
        return Answer.YES if value else Answer.NO


@dataclass(frozen=True, slots=True)
class Verdict:
    """An answer and, when it is unknown, why. Combines with Kleene's three-valued logic."""

    answer: Answer
    reasons: frozenset[str] = frozenset()

    @staticmethod
    def of(value: bool) -> Verdict:
        return YES if value else NO

    @staticmethod
    def unknown(reason: str) -> Verdict:
        return Verdict(Answer.UNKNOWN, frozenset({reason}))

    @staticmethod
    def from_answer(answer: Answer, reason: str) -> Verdict:
        """Wrap a plain answer; `reason` is attached only if the answer is unknown."""
        return Verdict.unknown(reason) if answer is Answer.UNKNOWN else Verdict(answer)

    @property
    def yes(self) -> bool:
        return self.answer is Answer.YES

    @property
    def no(self) -> bool:
        return self.answer is Answer.NO

    @property
    def unknown_(self) -> bool:
        return self.answer is Answer.UNKNOWN

    def __and__(self, other: Verdict) -> Verdict:
        if self.no or other.no:
            return NO
        if self.yes and other.yes:
            return YES
        return Verdict(Answer.UNKNOWN, self.reasons | other.reasons)

    def __or__(self, other: Verdict) -> Verdict:
        if self.yes or other.yes:
            return YES
        if self.no and other.no:
            return NO
        return Verdict(Answer.UNKNOWN, self.reasons | other.reasons)

    def __invert__(self) -> Verdict:
        if self.yes:
            return NO
        if self.no:
            return YES
        return self


YES = Verdict(Answer.YES)
NO = Verdict(Answer.NO)


def all_of(verdicts: Iterable[Verdict]) -> Verdict:
    """Kleene AND over any number of verdicts. Empty is YES."""
    result = YES
    for verdict in verdicts:
        result = result & verdict
        if result.no:
            return NO
    return result


def any_of(verdicts: Iterable[Verdict]) -> Verdict:
    """Kleene OR over any number of verdicts. Empty is NO."""
    result = NO
    for verdict in verdicts:
        result = result | verdict
        if result.yes:
            return YES
    return result
