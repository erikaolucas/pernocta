from __future__ import annotations

import pytest

from pernocta.sets import NO, YES, Answer, Verdict, all_of, any_of

U1 = Verdict.unknown("first")
U2 = Verdict.unknown("second")


@pytest.mark.parametrize(
    ("left", "right", "conjunction", "disjunction"),
    [
        (YES, YES, YES, YES),
        (YES, NO, NO, YES),
        (NO, NO, NO, NO),
        (YES, U1, U1, YES),
        (NO, U1, NO, U1),
    ],
)
def test_kleene_tables(
    left: Verdict, right: Verdict, conjunction: Verdict, disjunction: Verdict
) -> None:
    assert left & right == conjunction
    assert right & left == conjunction
    assert left | right == disjunction
    assert right | left == disjunction


def test_unknown_reasons_combine() -> None:
    combined = U1 & U2
    assert combined.answer is Answer.UNKNOWN
    assert combined.reasons == {"first", "second"}
    assert (U1 | U2).reasons == {"first", "second"}
    assert ~U1 == U1
    assert ~YES == NO


def test_quantifiers() -> None:
    assert all_of([]) == YES
    assert any_of([]) == NO
    assert all_of([YES, U1, NO]) == NO
    assert any_of([NO, U1, YES]) == YES
    assert all_of([YES, U1]).reasons == {"first"}


def test_from_answer_attaches_reason_only_when_unknown() -> None:
    assert Verdict.from_answer(Answer.YES, "why") == YES
    assert Verdict.from_answer(Answer.UNKNOWN, "why").reasons == {"why"}
