"""`pernocta check` and the MCP tool `check` (cli.md §5.2, api.md §4.2): every finding, graded,
with the project's numbers if asked (ADR 0031 §2); the MCP prompt `review_drift`, the
findings walked one by one, each with a fix for a person to accept; and the MCP resource
`pernocta://findings`, every finding, which an agent can follow."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas
from pernocta.api.uris import uri
from pernocta.problems import Finding, Severity

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.api.session import Session
    from pernocta.operations.check.work import CheckResult

_SCHEMAS: dict[str, schemas.Schema] = {
    "Stats": schemas.obj(
        "Stats",
        records={"type": "object", "additionalProperties": schemas.INTEGER},
        total=schemas.INTEGER,
        elements=schemas.INTEGER,
        bound=schemas.INTEGER,
        planned=schemas.INTEGER,
        external=schemas.INTEGER,
        unmapped=schemas.INTEGER,
        bound_lines=schemas.INTEGER,
        per_thousand_lines=schemas.nullable({"type": "number"}),
    ),
    "CheckResult": schemas.obj(
        "CheckResult",
        optional={
            "api": schemas.ref("ApiVersion"),
            "stats": schemas.ref("Stats"),
            "coupling": schemas.ref("Coupling"),
            "extracted": schemas.ref("Coupling"),
        },
        findings=schemas.array(schemas.ref("Finding")),
        counts=schemas.ref("Counts"),
    ),
}

# What review_drift lists stays within this many characters, as context_for_change's
# result does by default (api.md §4.16).
FINDINGS_LIMIT = 30_000
_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def _run(invocation: operations.Invocation, a: operations.Json) -> Result:
    from pernocta.operations.check import work

    return work.check(
        invocation.session(),
        a.get("refs", ()),
        set(a.get("select", ())),
        set(a.get("ignore", ())),
        a["stats"],
    )


def _lines(
    result: Result, finding: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    from pernocta.operations.check import text

    return text.check_lines(cast("CheckResult", result), finding)


def _refs(scope: str) -> list[str]:
    return [r for r in re.split(r"[\s,]+", scope) if r]


def _review_drift(
    session: Session, arguments: Mapping[str, str], finding: operations.FindingLine, here: Path
) -> str:
    from pernocta.api.results import counted, counts
    from pernocta.operations.check import work

    scope = _refs(arguments.get("scope", ""))
    found = sorted(work.check(session, scope).findings, key=lambda f: _ORDER[f.severity])
    within = f" within {', '.join(f'`{r}`' for r in scope)}" if scope else ""
    if not found:
        return (
            f"pernocta reports no findings{within}: the code and the structure agree as far "
            "as it can tell. Tell the person so; there is nothing to review."
        )
    listed, left = _bounded(found, finding)
    lines = [
        f"Review the findings pernocta reports{within}, and propose a fix for each, for "
        "the person to accept. Apply nothing until they do.",
        "",
        "For each finding, or each group of findings with one cause:",
        "",
        "1. Say what it means and where. Read the code, or the record it names (`get` on "
        "its ID), before judging it.",
        "2. Decide which side is wrong: the code drifted from the structure, or the "
        "structure no longer says what the code rightly does. When it's unclear, the "
        "requirements decide: `context_for_change` on the element links them.",
        "3. Propose one fix: a change to the code, or to the structure through `create`, "
        "`update`, `remove` or `use_template`, described but not yet called. Some findings, "
        "information about what pernocta can't know, need nothing: say so.",
        "",
        "Give the proposals as a list, most severe first, and wait for the person to "
        "accept, change or reject each. After applying the ones they accept, call `check` "
        "again and report what was resolved and what remains.",
        "",
        "```",
        *listed,
        "",
        counted(counts(tuple(found))),
        "```",
    ]
    if left:
        lines += [
            "",
            f"{left} more findings are left out, to stay within {FINDINGS_LIMIT} "
            "characters: call `check` for them once these are dealt with.",
        ]
    return "\n".join(lines)


def _bounded(found: list[Finding], finding: operations.FindingLine) -> tuple[list[str], int]:
    """The findings' lines while they fit in FINDINGS_LIMIT, and how many were left out."""
    lines: list[str] = []
    size = 0
    for index, f in enumerate(found):
        line = finding(f)
        size += len(line) + 1
        if size > FINDINGS_LIMIT and lines:
            return lines, len(found) - index
        lines.append(line)
    return lines, 0


OPERATIONS = (
    operations.Operation(
        name="check",
        params=(
            operations.Param(
                "refs",
                {
                    **schemas.STRINGS,
                    "description": "Only findings on these records. " + operations.REFERENCE,
                },
                operations.texts,
                positional=True,
                metavar="[REFS]...",
            ),
            operations.Param(
                "select",
                {
                    **schemas.STRINGS,
                    "description": "Only these finding codes (`D1`, `G10`, …), comma-separated "
                    "or repeated.",
                },
                operations.codes,
                option="select-findings",
                metavar="CODES",
            ),
            operations.Param(
                "ignore",
                {**schemas.STRINGS, "description": "Leave out these finding codes."},
                operations.codes,
                option="ignore-findings",
                metavar="CODES",
            ),
            operations.Param(
                "stats",
                {
                    **schemas.BOOLEAN,
                    "default": False,
                    "description": "Also the whole model's size: records by type, elements "
                    "bound and planned, unmapped files, and records per thousand lines of "
                    "bound code (the budget is 3 to 15).",
                },
                operations.flag,
            ),
        ),
        result="CheckResult",
        schemas=_SCHEMAS,
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(
            ("check",),
            "Report every finding, limited to REFS if given. Fails on errors only.",
            lambda result, arguments: 1 if cast("CheckResult", result).failed else 0,
        ),
        agent=operations.Agent(
            "check",
            "Check the project",
            "Findings: where the code and the model disagree (a binding to code that doesn't "
            "exist, code no element covers), broken references, records that don't conform "
            "to their templates, violated invariants, and type mismatches across connections. "
            "Graded: an error is definite, a warning possible, info an open question. Scope "
            "it to records with `refs` (an element covers its descendants, ports and "
            "connections), or to finding codes with `select` and `ignore`. Run it after "
            "changing code or structure.",
        ),
    ),
)

PROMPTS = (
    operations.Prompt(
        name="review_drift",
        title="Review drift",
        description=(
            "Walk pernocta's findings, most severe first, and propose a fix for each, in the "
            "code or the structure, for you to accept before anything is applied."
        ),
        arguments=(
            operations.Argument(
                "scope",
                "Only the findings on these elements or records, separated by spaces or "
                "commas. Without it, every finding.",
            ),
        ),
        render=_review_drift,
    ),
)


def _findings(session: Session, uri: str, values: Mapping[str, str]) -> str:
    from pernocta.operations.check.work import CheckResult

    return json.dumps(CheckResult(session.load().findings).to_json(), ensure_ascii=False)


RESOURCES = (
    operations.Resource(
        uri("findings"),
        "findings",
        "Every finding, as `check` gives them",
        "application/json",
        _findings,
    ),
)
