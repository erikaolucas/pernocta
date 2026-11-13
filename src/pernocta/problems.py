"""Load errors and findings (record-format §6)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Location:
    file: Path | None = None
    line: int | None = None
    record: str | None = None  # the record's key: an ID or a registry name
    field: str | None = None

    def __str__(self) -> str:
        where = "" if self.file is None else str(self.file)
        if self.line is not None:
            where += f":{self.line}"
        if self.record is not None:
            where += f" [{self.record}]"
        if self.field is not None:
            where += f".{self.field}"
        return where.strip() or "<model>"


@dataclass(frozen=True, slots=True)
class Problem:
    """One reason a file cannot be loaded."""

    location: Location
    message: str

    def __str__(self) -> str:
        return f"{self.location}: {self.message}"


class LoadError(Exception):
    """The model cannot be loaded. Carries every problem found, not just the first."""

    def __init__(self, problems: list[Problem]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(str(problem) for problem in problems))


@dataclass(frozen=True, slots=True)
class Finding:
    """Something `pernocta check` reports about a model that did load."""

    code: str
    severity: Severity
    message: str
    location: Location

    def __str__(self) -> str:
        return f"{self.location}: {self.severity} {self.code}: {self.message}"


def finding_order(finding: Finding) -> tuple[str, int, str, str, str, str]:
    """Findings are reported in file order, then by record, field, code and message."""
    where = finding.location
    return (
        str(where.file or ""),
        where.line or 0,
        where.record or "",
        where.field or "",
        finding.code,
        finding.message,
    )
