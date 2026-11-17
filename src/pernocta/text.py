"""Text both interfaces and several slices share: findings and references as they read.
Each operation's own text is its slice's (ADR 0034 §3): what the CLI prints (cli.md §5),
and what MCP tools return beside their JSON (api.md §8). Plain text; the CLI adds colour
where a terminal wants it."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from pernocta.api import Finding, Location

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
