"""Results as text: what the CLI prints (cli.md §5), and what MCP tools return beside their
JSON (api.md §8). Plain text; the CLI adds colour where a terminal wants it."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote, urlparse

from pernocta.api import Finding, Location, Severity
from pernocta.api.results import (
    CheckResult,
    ContextResult,
    GetResult,
    ListResult,
    NewRequirementResult,
    WriteResult,
    counted,
    counts,
)
from pernocta.check.stats import Stats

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
    """Every finding, then the counts, or that there are none; then the stats, if asked."""
    if not result.findings:
        lines = ["no findings"]
    else:
        lines = [*(finding(f) for f in result.findings), "", counted(counts(result.findings))]
    if result.stats is not None:
        lines += ["", *stats_lines(result.stats)]
    return lines


def stats_lines(stats: Stats) -> list[str]:
    records = ", ".join(_number(n, t) for t, n in stats.records.items())
    rate = stats.per_thousand
    per = "no code is bound" if rate is None else f"{rate} records per thousand lines"
    return [
        f"records: {stats.total}" + (f" ({records})" if records else ""),
        f"elements: {stats.elements}, {stats.bound} bound, {stats.planned} planned, "
        f"{stats.external} external",
        f"unmapped: {_number(stats.unmapped, 'file')}",
        f"bound code: {_number(stats.bound_lines, 'line')}; {per}",
    ]


def _number(n: int, noun: str) -> str:
    noun = "template record" if noun == "template" else noun
    return f"{n:,} {noun}{'s' * (n != 1)}"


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


# ---- context for a change (api.md §4.16)

_SHOWN_ELSEWHERE = {"id", "name", "parent", "templates", "satisfies", "binds"}


def _set(value: object) -> str:
    """An interval as it reads: `data, trigger` for an exact set, else its JSON."""
    if isinstance(value, dict):
        table = cast(dict[str, Any], value)
        exact = table.get("exact")
        if len(table) == 1 and exact is not None:
            return (
                ", ".join(str(v) for v in cast(list[Any], exact))
                if isinstance(exact, list)
                else str(exact)
            )
    return json.dumps(value, ensure_ascii=False)


def _port_text(port: dict[str, Any]) -> str:
    parts = [shown(port["ref"]), port["direction"]]
    if "kinds" in port:
        parts.append(_set(port["kinds"]))
    if "type" in port:
        parts.append(f"type {_set(port['type'])}")
    return " ".join(parts) + _description(port)


def _description(fields: dict[str, Any]) -> str:
    return f": {fields['description']}" if fields.get("description") else ""


def _toward(port: dict[str, Any]) -> str:
    return "to" if port["direction"] == "produces" else "from"


def _finding_from(value: dict[str, Any]) -> Finding:
    where = value["location"]
    location = Location(
        Path(where["file"]) if where["file"] else None,
        where["line"],
        where["record"],
        where["field"],
    )
    return Finding(value["code"], Severity(value["severity"]), value["message"], location)


def _requirement(link: dict[str, Any], pernocta_dir: Path, here: Path) -> str:
    if link["title"] is None:
        return f"{link['id']}: missing"
    file = os.path.relpath(pernocta_dir / link["file"], here)
    text = f"{link['id']} ({link['kind']}): {link['title']}; {file}"
    sections = ", ".join(f"{s['slug']} (line {s['line']})" for s in link["sections"])
    return f"{text}; sections {sections}" if sections else text


def _code(entry: dict[str, Any], here: Path) -> list[str]:
    locations = cast(list[dict[str, Any]], entry.get("locations", []))
    if not locations:
        answer = entry.get("resolves")
        found = "can't be checked" if answer is None else f"resolves {answer}"
        return [f"{entry['binding']}: {found}"]
    lines: list[str] = []
    for location in locations:
        uri: str = location["uri"]
        path = os.path.relpath(unquote(urlparse(uri).path), here)
        span = location.get("range")
        place = f"{path}:{span['start']['line']}-{span['end']['line']}" if span else path
        what = " ".join(str(location[k]) for k in ("kind", "name") if location.get(k))
        lines.append(f"{place} {what}".rstrip())
    return lines


def context_lines(
    result: ContextResult, finding: FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    """What an agent needs before a change: each element's record, requirements (by file,
    not text), invariants in words, findings, ports, neighbours, code, templates and
    children; then what was left out, and how to ask for it."""
    lines = [result.summary()]
    focus = result.requirement
    if focus is not None:
        lines += ["", f"requirement {_requirement(focus, pernocta_dir, here)}"]
        if focus["parent"] is not None:
            lines.append(f"  parent {_requirement(focus['parent'], pernocta_dir, here)}")
        lines += [f"  child {_requirement(c, pernocta_dir, here)}" for c in focus["children"]]
    for element in result.elements:
        parent = element["parent"]
        inside = f", in {parent['path'] or parent['id']}" if parent else ""
        lines += ["", f"element {shown(element['ref'])}{inside}"]
        for key, value in cast(dict[str, Any], element["record"]).items():
            if key not in _SHOWN_ELSEWHERE:
                value = _set(value) if key == "kinds" else json.dumps(value, ensure_ascii=False)
                lines.append(f"  {key} = {value}")
        sections: list[tuple[str, list[str]]] = [
            (
                "requirements",
                [_requirement(r, pernocta_dir, here) for r in element["requirements"]],
            ),
            (
                "invariants",
                [
                    f"[{i['status']}] {i['statement']} ({i['ref']['id']}, {i['relation']})"
                    for i in element["invariants"]
                ],
            ),
            ("findings", [finding(_finding_from(f)) for f in element["findings"]]),
            (
                "ports",
                [
                    line
                    for p in element["ports"]
                    for line in (
                        _port_text(p),
                        *(f"  {_toward(p)} {shown(c['peer'])}" for c in p["connections"]),
                    )
                ],
            ),
            (
                "neighbours",
                [
                    line
                    for n in element["neighbours"]
                    for line in (
                        shown(n["ref"])
                        + (f", {n['lifecycle_status']}" if n["lifecycle_status"] else "")
                        + _description(n),
                        *(f"  {_port_text(p)}" for p in n["ports"]),
                    )
                ],
            ),
            ("code", [line for c in element["code"] for line in _code(c, here)]),
            (
                "templates",
                [
                    f"{t['template'] or '?'}: as {shown(t['of'])} in {t['instance']}"
                    + (f", with {', '.join(shown(w) for w in t['with'])}" if t["with"] else "")
                    for t in element["templates"]
                ],
            ),
            ("children", [shown(c) for c in element["children"]]),
        ]
        for section, entries in sections:
            if entries:
                lines += [f"{section}:", *(f"  {e}" for e in entries)]
    if result.omitted:
        lines += ["", f"omitted, to stay within {result.limit} characters:"]
        for item in result.omitted:
            of = f" of {shown(item['element'])}" if item["element"] else ""
            refs = cast(list[dict[str, Any]], item["refs"])
            listed = f" ({', '.join(shown(r) for r in refs)})" if refs else ""
            lines.append(f"  {item['count']} {item['what']}{of}{listed}: {item['ask']}")
    return lines
