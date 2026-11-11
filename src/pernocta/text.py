"""Results as text: what the CLI prints (cli.md §5), and what MCP tools return beside their
JSON (api.md §8). Plain text; the CLI adds colour where a terminal wants it."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from pernocta.api.results import (
    CheckResult,
    GetResult,
    ListResult,
    NewRequirementResult,
    WriteResult,
    counted,
    counts,
)
from pernocta.store.problems import Finding, Location

type FindingLine = Callable[[Finding], str]


def where(location: Location, pernocta_dir: Path, here: Path) -> str:
    """`file:line`, the file relative to `here` if it is the project's."""
    if location.file is None:
        return "pernocta"
    path = location.file
    candidate = pernocta_dir / path
    shown = os.path.relpath(candidate, here) if candidate.exists() else path.as_posix()
    return f"{shown}:{location.line}" if location.line is not None else shown


def finding_line(finding: Finding, place: str, severity: str | None = None) -> str:
    """One finding: where, severity, code, the record and field, and the message."""
    record = finding.location.record
    field = finding.location.field
    target = "" if record is None else f" [{record}{'.' + field if field else ''}]"
    return f"{place}: {severity or finding.severity} {finding.code}{target} {finding.message}"


def plain_findings(pernocta_dir: Path, here: Path) -> FindingLine:
    """Findings without colour, with files relative to `here`."""
    return lambda f: finding_line(f, where(f.location, pernocta_dir, here))


def shown(ref: dict[str, Any]) -> str:
    """A reference by path and ID, its context first unless it is the model."""
    path = ref.get("path")
    context = "" if ref.get("context") == "model" else f"{ref.get('context')}:"
    return f"{path} ({context}{ref['id']})" if path else f"{context}{ref['id']}"


def entry(value: Any) -> str:
    """One neighbourhood entry on a line: references by path and ID, then the rest."""
    if not isinstance(value, dict):
        return str(value)
    fields = cast(dict[str, Any], value)
    if "record_type" in fields:  # a reference object
        return shown(fields)
    parts: list[str] = []
    for key, item in fields.items():
        if isinstance(item, dict) and "record_type" in item:
            reference = shown(cast(dict[str, Any], item))
            parts.append(reference if key == "ref" else f"{key} {reference}")
        elif isinstance(item, list) and item:
            inner = "; ".join(entry(v) for v in cast(list[Any], item))
            parts.append(f"{key}: {inner}")
        elif item not in (None, [], {}):
            parts.append(f"{key}: {item}")
    return ", ".join(parts)


def get_lines(result: GetResult, finding: FindingLine) -> list[str]:
    """A record (its summary first), its fields, its neighbourhood and its findings."""
    lines = [result.ref.summary()]
    lines += [
        f"  {key} = {json.dumps(value, ensure_ascii=False)}" for key, value in result.record.items()
    ]
    for section, entries in result.neighbourhood.items():
        if not entries:
            continue
        lines += ["", f"{section}:"]
        if isinstance(entries, dict):
            for key, value in cast(dict[str, Any], entries).items():
                lines.append(f"  {key}: {json.dumps(value, ensure_ascii=False)}")
        elif isinstance(entries, list):
            lines += [f"  {entry(e)}" for e in cast(list[Any], entries)]
        else:
            lines.append(f"  {entry(entries)}")
    if result.findings:
        lines += ["", *(finding(f) for f in result.findings)]
    return lines


def check_lines(result: CheckResult, finding: FindingLine) -> list[str]:
    """Every finding, then the counts; or that there are none."""
    if not result.findings:
        return ["no findings"]
    return [*(finding(f) for f in result.findings), "", counted(counts(result.findings))]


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


def requirement_lines(result: NewRequirementResult) -> list[str]:
    return [result.summary()]


def list_lines(result: ListResult) -> list[str]:
    """One record a line, with its title or description, and where the next page starts."""
    lines: list[str] = []
    for item in result.items:
        extra = item.get("title") or item.get("description")
        name = item.get("name") if not item.get("path") else None
        label = shown(item) if name is None else f"{name} ({item['id']})"
        lines.append(f"{label}: {extra}" if extra else label)
    if not lines:
        lines.append("no records")
    if result.next is not None:
        lines.append(f"more from {result.next}")
    return lines
