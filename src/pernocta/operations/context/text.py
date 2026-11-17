"""`context_for_change` as text: what an agent needs before a change, each element's parts
in the order the result keeps them, then what was left out."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote, urlparse

from pernocta.api import Finding, Location, Severity
from pernocta.operations.context.work import ContextResult
from pernocta.text import FindingLine, shown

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
