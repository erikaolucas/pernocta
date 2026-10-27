"""Links between requirements and the model (structure-format §10).

| Code | Finding |
|---|---|
| D7 | A `satisfies` naming a requirement, or a section of one, that doesn't exist (RL3); |
|    | a requirement's `parent` that doesn't exist |
| RL2 | A requirement's generated block that doesn't match the model |
| RQ3 | Requirements whose `parent`s form a cycle |

The forward links, `satisfies`, are the source of truth (RL1). Each requirement's
generated block lists the elements that satisfy it, and is rewritten by pernocta's writes,
never silently in CI (RL2, P2).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from pathlib import Path

from pernocta.model.model import Model
from pernocta.requirements import Requirement, render_block, with_block
from pernocta.store.problems import Finding, Location, Severity

Locate = Callable[[str, str], Location]


def _split(reference: str) -> tuple[str, str | None]:
    key, _, section = reference.partition("#")
    return key, section or None


def satisfying(model: Model, requirement: Requirement) -> list[tuple[str, str | None]]:
    """The (element, section) pairs whose `satisfies` name this requirement, sorted."""
    pairs: set[tuple[str, str | None]] = set()
    for element in model.elements.values():
        for reference in element.satisfies:
            key, section = _split(reference)
            if key == requirement.id:
                pairs.add((element.id, section))
    return sorted(pairs, key=lambda pair: (pair[0], pair[1] or ""))


def block_lines(model: Model, requirement: Requirement, locate: Locate) -> list[str]:
    """The generated block's lines (record-format §7.2)."""
    lines: list[str] = []
    here = requirement.file.parent
    for element_id, section in satisfying(model, requirement):
        element = model.elements[element_id]
        where = locate("element", element_id).file or Path("model/elements.toml")
        link = Path(os.path.relpath(where, here)).as_posix()
        exact = element.kinds.exact
        kinds = f" ({', '.join(sorted(exact))})" if exact else ""
        line = f"- [{element_id}]({link}) {element.name}{kinds}"
        if section is not None:
            heading = requirement.slugs.get(section)
            text = heading.text if heading is not None else section
            line += f", section [{text}](#{section})"
        lines.append(line)
    return lines


def rendered(
    model: Model, requirements: Mapping[str, Requirement], locate: Locate
) -> dict[Path, str]:
    """Each requirement file as it would be with its block up to date."""
    return {
        r.file: with_block(r.text, render_block(block_lines(model, r, locate)))
        for r in requirements.values()
    }


def link_findings(
    model: Model, requirements: Mapping[str, Requirement], locate: Locate
) -> list[Finding]:
    findings: list[Finding] = []
    holders: list[tuple[str, str, frozenset[str]]] = [
        ("element", e.id, e.satisfies) for e in model.elements.values()
    ] + [("invariant", i.id, i.satisfies) for i in model.invariants.values()]
    for record_type, key, references in sorted(holders, key=lambda h: h[1]):
        for reference in sorted(references):
            target, section = _split(reference)
            requirement = requirements.get(target)
            where = Location(
                file=locate(record_type, key).file,
                line=locate(record_type, key).line,
                record=key,
                field="satisfies",
            )
            if requirement is None:
                message = f"requirement {target} does not exist"
            elif section is not None and section not in requirement.slugs:
                message = f"requirement {target} has no section #{section}"
            else:
                continue
            findings.append(Finding("D7", Severity.ERROR, message, where))
    for requirement in requirements.values():
        where = Location(file=requirement.file, line=2, record=requirement.id, field="parent")
        if requirement.parent is not None and requirement.parent not in requirements:
            findings.append(
                Finding(
                    "D7",
                    Severity.ERROR,
                    f"parent requirement {requirement.parent} does not exist",
                    where,
                )
            )
    findings += _cycles(requirements)
    up_to_date = rendered(model, requirements, locate)
    for requirement in requirements.values():
        if up_to_date[requirement.file] != requirement.text:
            findings.append(
                Finding(
                    "RL2",
                    Severity.WARNING,
                    "the implemented-by block doesn't match the model: `pernocta format` "
                    "rewrites it",
                    Location(
                        file=requirement.file, line=requirement.block_line, record=requirement.id
                    ),
                )
            )
    return findings


def _cycles(requirements: Mapping[str, Requirement]) -> list[Finding]:
    findings: list[Finding] = []
    reported: set[str] = set()
    for start in sorted(requirements):
        chain = [start]
        current = requirements[start].parent
        while current is not None and current in requirements and current not in chain:
            chain.append(current)
            current = requirements[current].parent
        if current != start or start in reported:
            continue
        reported.update(chain)
        shown = " → ".join([*chain, start])
        requirement = requirements[start]
        findings.append(
            Finding(
                "RQ3",
                Severity.ERROR,
                f"`parent` cycle: {shown}",
                Location(file=requirement.file, line=2, record=start, field="parent"),
            )
        )
    return findings
