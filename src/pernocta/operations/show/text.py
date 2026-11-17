"""Records as text: one record with its fields, neighbourhood and findings; a page of
records, one a line."""

from __future__ import annotations

import json
from typing import Any, cast

from pernocta.api.results import GetResult, ListResult
from pernocta.text import FindingLine, entry, shown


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
