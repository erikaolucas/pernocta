"""`diff` as text: the two states, then the comparison as `pernocta.text` gives it, or that
nothing changed."""

from __future__ import annotations

from pernocta.api.results import Json
from pernocta.operations.diff.work import DiffResult
from pernocta.text import FindingLine, comparison_lines


def diff_lines(result: DiffResult, finding: FindingLine) -> list[str]:
    lines = [f"from {_shown(result.base)} to {_shown(result.head)}"]
    return [*lines, *(comparison_lines(result.comparison, finding) or ["nothing changed"])]


def _shown(revision: Json | None) -> str:
    if revision is None:
        return "the working tree"
    return f"{revision['rev']} ({revision['commit'][:12]})"
