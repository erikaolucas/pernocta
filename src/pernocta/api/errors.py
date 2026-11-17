"""The API's errors (api.md §6): each has a JSON form, which frontends show as they see fit."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pernocta.api.version import API_VERSION
from pernocta.problems import Problem


class PernoctaError(Exception):
    """Something an operation can't do. The message says what, for a person or an agent."""

    type_name = "PernoctaError"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def details(self) -> dict[str, Any]:
        return {}

    def to_json(self) -> dict[str, Any]:
        return {
            "api": API_VERSION,
            "error": {"type": self.type_name, "message": self.message, **self.details()},
        }


class ProjectNotFound(PernoctaError):
    type_name = "ProjectNotFound"

    def __init__(self, start: Path) -> None:
        super().__init__(f"no pernocta project in {start} or any directory above it")
        self.start = start

    def details(self) -> dict[str, Any]:
        return {"start": str(self.start)}


class ProjectLoadError(PernoctaError):
    type_name = "ProjectLoadError"

    def __init__(self, problems: Sequence[Problem], rev: str | None = None) -> None:
        count = len(problems)
        at = "" if rev is None else f" at {rev}"
        super().__init__(f"the project can't be loaded{at}: {count} problem{'s' * (count != 1)}")
        self.problems = tuple(problems)

    def details(self) -> dict[str, Any]:
        return {
            "problems": [
                {"location": _location(problem), "message": problem.message}
                for problem in self.problems
            ]
        }


class UnknownReference(PernoctaError):
    type_name = "UnknownReference"

    def __init__(self, ref: str, looked_for: str) -> None:
        super().__init__(f"{ref!r} names nothing: {looked_for}")
        self.ref = ref
        self.looked_for = looked_for

    def details(self) -> dict[str, Any]:
        return {"ref": self.ref, "looked_for": self.looked_for}


class UsageError(PernoctaError):
    type_name = "UsageError"


class AlreadyExists(PernoctaError):
    type_name = "AlreadyExists"

    def __init__(self, path: Path) -> None:
        super().__init__(f"{path} already exists")
        self.path = path

    def details(self) -> dict[str, Any]:
        return {"path": str(self.path)}


class StaleWrite(PernoctaError):
    type_name = "StaleWrite"

    def __init__(self, files: Sequence[str]) -> None:
        super().__init__(
            "files changed while the operation ran, so nothing was written: " + ", ".join(files)
        )
        self.files = tuple(files)

    def details(self) -> dict[str, Any]:
        return {"files": list(self.files)}


class InvalidChange(PernoctaError):
    """A write refused before anything was written (api.md §4.9)."""

    type_name = "InvalidChange"

    def __init__(self, message: str, problems: Sequence[Problem]) -> None:
        super().__init__(message)
        self.problems = tuple(problems)

    def details(self) -> dict[str, Any]:
        return {
            "problems": [
                {"location": _location(problem), "message": problem.message}
                for problem in self.problems
            ]
        }


class FetchFailed(PernoctaError):
    """Grammars that couldn't be downloaded (api.md §4.11)."""

    type_name = "FetchFailed"


def _location(problem: Problem) -> dict[str, Any]:
    where = problem.location
    return {
        "file": None if where.file is None else where.file.as_posix(),
        "line": where.line,
        "record": where.record,
        "field": where.field,
    }
