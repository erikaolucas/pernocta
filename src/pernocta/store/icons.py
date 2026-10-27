"""Kind icons: the file exists inside its owner's root, and is a graphics-only SVG."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path

from pernocta import files
from pernocta.model.records import Kind
from pernocta.store.problems import Finding, Location, Severity
from pernocta.store.svg import svg_problems


def icon_findings(
    kinds: Iterable[Kind], root: Path, locate: Callable[[str], Location]
) -> list[Finding]:
    """D7 for a missing icon file; K1 for one that isn't a graphics-only SVG.

    `root` is the owner's root, against which icon paths resolve: a pack's directory, or
    the project root.
    """
    findings: list[Finding] = []
    for kind in sorted(kinds, key=lambda k: k.name):
        if kind.icon is None:
            continue
        where = replace(locate(kind.name), field="icon")
        path = root / kind.icon
        if not files.is_file(path):
            findings.append(
                Finding("D7", Severity.ERROR, f"icon file {kind.icon} does not exist", where)
            )
            continue
        if not path.resolve().is_relative_to(root.resolve()):
            problems = [f"{kind.icon} leads outside its owner's directory"]
        else:
            problems = svg_problems(files.read_bytes(path))
        if problems:
            findings.append(
                Finding(
                    "K1",
                    Severity.ERROR,
                    "icon is not a graphics-only SVG, so it is not used: " + "; ".join(problems),
                    where,
                )
            )
    return findings
