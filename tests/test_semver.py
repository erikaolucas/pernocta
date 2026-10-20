"""pernocta's own semver: versions, precedence and ranges (ADR 0014 §6)."""

from __future__ import annotations

import pytest

from pernocta.semver import Range, Version


def _v(text: str) -> Version:
    return Version.parse(text)


def test_precedence_follows_semver_org() -> None:
    ordered = [
        "1.0.0-alpha",
        "1.0.0-alpha.1",
        "1.0.0-alpha.beta",
        "1.0.0-beta",
        "1.0.0-beta.2",
        "1.0.0-beta.11",
        "1.0.0-rc.1",
        "1.0.0",
        "2.0.0",
        "2.1.0",
        "2.1.1",
    ]
    assert sorted(ordered, key=lambda t: _v(t).precedence) == ordered
    assert _v("1.0.0+build.1").precedence == _v("1.0.0").precedence
    assert str(_v("1.2.3-rc.1+b5")) == "1.2.3-rc.1+b5"


@pytest.mark.parametrize("text", ["1.2", "01.2.3", "1.2.3-", "v1.2.3", "1.2.3-01", ""])
def test_bad_versions(text: str) -> None:
    with pytest.raises(ValueError, match="not a semver version"):
        Version.parse(text)


@pytest.mark.parametrize(
    ("text", "admitted", "refused"),
    [
        ("*", ["0.0.1", "9.9.9"], ["1.0.0-rc.1"]),
        ("1.2.3", ["1.2.3", "1.2.3+b"], ["1.2.4"]),
        (">=1.2.0 <2.0.0", ["1.2.0", "1.9.9"], ["1.1.9", "2.0.0", "1.5.0-beta"]),
        ("<1.0.0 || >=2.0.0", ["0.9.0", "2.0.0"], ["1.0.0", "1.5.0"]),
        (">1.0.0 <=1.1.0", ["1.0.1", "1.1.0"], ["1.0.0", "1.1.1"]),
        # npm's rule: a pre-release only with a pre-release comparator on the same x.y.z
        (">=1.0.0-rc.1 <2.0.0", ["1.0.0-rc.1", "1.0.0-rc.2", "1.0.0", "1.5.0"], ["1.5.0-beta"]),
        ("=1.0.0-rc.1", ["1.0.0-rc.1"], ["1.0.0-rc.2", "1.0.0"]),
    ],
)
def test_ranges(text: str, admitted: list[str], refused: list[str]) -> None:
    version_range = Range.parse(text)
    assert [v for v in admitted if not version_range.admits(_v(v))] == []
    assert [v for v in refused if version_range.admits(_v(v))] == []


@pytest.mark.parametrize("text", ["", ">=", "1.2", "^1.0.0", "~1.0.0", "1.0.0 ||", ">= 1.0.0"])
def test_bad_ranges(text: str) -> None:
    with pytest.raises(ValueError, match=r"not a version range|not a semver version"):
        Range.parse(text)
