"""Set machinery (P14): three-valued logic, domains, intervals and grades."""

from pernocta.sets.bounds import (
    Bounds,
    DomainOps,
    Grade,
    Graded,
    SetOps,
    bounds_from_interval,
    consistent,
    contained,
    grade_flow,
    unify,
)
from pernocta.sets.domain import Domain
from pernocta.sets.finite import FinitePoset
from pernocta.sets.logic import NO, YES, Answer, Verdict, all_of, any_of
from pernocta.sets.ranges import KeyScheme, RangeDomain

__all__ = [
    "NO",
    "YES",
    "Answer",
    "Bounds",
    "Domain",
    "DomainOps",
    "FinitePoset",
    "Grade",
    "Graded",
    "KeyScheme",
    "RangeDomain",
    "SetOps",
    "Verdict",
    "all_of",
    "any_of",
    "bounds_from_interval",
    "consistent",
    "contained",
    "grade_flow",
    "unify",
]
