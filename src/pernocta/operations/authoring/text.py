"""Writes as text: what a write created, updated and removed, the findings it added and
resolved, and the files it wrote."""

from __future__ import annotations

from pathlib import Path

from pernocta.api.results import WriteResult
from pernocta.text import FindingLine


def write_lines(result: WriteResult, finding: FindingLine) -> list[str]:
    """What a write created, updated and removed, then the findings it added and resolved."""
    lines: list[str] = []
    for verb, refs in (
        ("created", result.created),
        ("updated", result.updated),
        ("removed", result.removed),
    ):
        lines += [f"{verb} {ref.summary()}" for ref in refs]
    for heading, findings in (
        ("added", result.findings_added),
        ("resolved", result.findings_resolved),
    ):
        if findings:
            lines += ["", f"findings {heading}:", *(f"  {finding(f)}" for f in findings)]
    return lines


def file_lines(files: tuple[str, ...], pernocta_dir: Path) -> list[str]:
    """The files a write wrote or removed, relative to `pernocta/`."""
    return [
        f"wrote {path}" if (pernocta_dir / path).exists() else f"removed {path}" for path in files
    ]
