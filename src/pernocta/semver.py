"""pernocta's own semver: pack versions, and the ranges that select them (ADR 0014 §6).

This is pernocta's metadata, kept apart from any `semver` pack that models semver for
projects (ADR 0014 §10).

- **Versions** are semver 2.0.0. Build metadata (`+…`) doesn't count for precedence.
- **Ranges** are comparators `=`, `>`, `>=`, `<`, `<=` on full versions, space-separated for
  "and", with `||` for "or"; `*` is any version, and a bare version means `=`.
- **Pre-releases** follow npm: a pre-release is admitted only by an "and" group with a
  comparator naming a pre-release of the same `major.minor.patch`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SEMVER = (
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?"
)
_VERSION = re.compile(SEMVER)
_COMPARATOR = re.compile(r"(>=|<=|>|<|=)?(\S+)")

# Release sorts after its pre-releases; numeric identifiers sort before alphanumeric ones.
Precedence = tuple[int, int, int, int, tuple[tuple[int, int, str], ...]]


@dataclass(frozen=True, slots=True)
class Version:
    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: str = ""

    @classmethod
    def parse(cls, text: str) -> Version:
        match = _VERSION.fullmatch(text)
        if match is None:
            raise ValueError(f"not a semver version: {text!r}")
        major, minor, patch, prerelease, build = match.groups()
        return cls(
            int(major),
            int(minor),
            int(patch),
            tuple(prerelease.split(".")) if prerelease else (),
            build or "",
        )

    @property
    def core(self) -> tuple[int, int, int]:
        return self.major, self.minor, self.patch

    @property
    def is_prerelease(self) -> bool:
        return bool(self.prerelease)

    @property
    def precedence(self) -> Precedence:
        identifiers = tuple(
            (0, int(part), "") if part.isdigit() else (1, 0, part) for part in self.prerelease
        )
        return (*self.core, 0 if self.prerelease else 1, identifiers)

    def __str__(self) -> str:
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text += "-" + ".".join(self.prerelease)
        return text + (f"+{self.build}" if self.build else "")


@dataclass(frozen=True, slots=True)
class Comparator:
    operator: str  # "=", ">", ">=", "<" or "<="
    version: Version

    def admits(self, version: Version) -> bool:
        a, b = version.precedence, self.version.precedence
        match self.operator:
            case "=":
                return a == b
            case ">":
                return a > b
            case ">=":
                return a >= b
            case "<":
                return a < b
            case _:
                return a <= b


@dataclass(frozen=True, slots=True)
class Range:
    text: str
    groups: tuple[tuple[Comparator, ...], ...]  # "or" of "and" groups; an empty group is `*`

    @classmethod
    def parse(cls, text: str) -> Range:
        groups: list[tuple[Comparator, ...]] = []
        for raw_group in text.split("||"):
            tokens = raw_group.split()
            if not tokens:
                raise ValueError(f"not a version range: {text!r} has an empty alternative")
            comparators: list[Comparator] = []
            for token in tokens:
                if token == "*":
                    continue
                match = _COMPARATOR.fullmatch(token)
                assert match is not None  # \S+ matches any token
                operator, version = match.groups()
                try:
                    comparators.append(Comparator(operator or "=", Version.parse(version)))
                except ValueError as error:
                    raise ValueError(f"not a version range: {text!r}: {error}") from None
            groups.append(tuple(comparators))
        return cls(text, tuple(groups))

    def admits(self, version: Version) -> bool:
        for group in self.groups:
            if not all(comparator.admits(version) for comparator in group):
                continue
            if not version.is_prerelease or any(
                c.version.is_prerelease and c.version.core == version.core for c in group
            ):
                return True
        return False

    def __str__(self) -> str:
        return self.text


def check_range(text: str) -> str | None:
    """For codecs: None if `text` is a range, else why not."""
    try:
        Range.parse(text)
    except ValueError as error:
        return str(error)
    return None
