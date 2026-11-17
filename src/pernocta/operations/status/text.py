"""`status` as text: what it was compared with, then the comparison as `pernocta.text`
gives it, or that nothing changed."""

from __future__ import annotations

from pernocta.operations.status.work import StatusResult
from pernocta.text import FindingLine, comparison_lines


def status_lines(result: StatusResult, finding: FindingLine) -> list[str]:
    base = result.base
    lines = [f"against {base['rev']} ({base['commit'][:12]})"]
    return [*lines, *(comparison_lines(result.comparison, finding) or ["nothing changed"])]
