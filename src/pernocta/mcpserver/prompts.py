"""The MCP server's prompts (ADR 0028 §1, api.md §8): workflows a person starts, each one
message that says what to do and carries what pernocta knows for it, so the agent begins
with the context in hand rather than a first tool call.

- `scope_change`: a change within one element, or the elements satisfying a requirement,
  with `context_for_change`'s text.
- `review_drift`: the findings, most severe first, each to be explained and given a fix
  for a person to accept.

`propose_structure` waits for structural diffs (ADR 0029).

Pure: nothing here knows the SDK, so prompts are tested by rendering them on a session.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from pernocta import text
from pernocta.api import Finding, Severity
from pernocta.api.errors import UsageError
from pernocta.api.results import counted, counts
from pernocta.api.session import Session

type Render = Callable[[Session, Mapping[str, str], text.FindingLine, Path], str]

# What review_drift lists stays within this many characters, as context_for_change's
# result does by default (api.md §4.16).
FINDINGS_LIMIT = 30_000
_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


@dataclass(frozen=True)
class Argument:
    name: str
    description: str
    required: bool = False


@dataclass(frozen=True)
class Prompt:
    name: str
    title: str
    description: str
    arguments: tuple[Argument, ...]
    render: Render

    def text(
        self,
        session: Session,
        arguments: Mapping[str, str],
        finding: text.FindingLine,
        here: Path,
    ) -> str:
        """The prompt's message, after checking its arguments."""
        known = {a.name for a in self.arguments}
        unknown = sorted(set(arguments) - known)
        if unknown:
            raise UsageError(f"`{self.name}` takes no argument {', '.join(unknown)}")
        given = {k: v.strip() for k, v in arguments.items() if v.strip()}
        missing = [a.name for a in self.arguments if a.required and a.name not in given]
        if missing:
            raise UsageError(f"`{self.name}` needs {', '.join(missing)}")
        return self.render(session, given, finding, here)


def _scope_change(
    session: Session, arguments: Mapping[str, str], finding: text.FindingLine, here: Path
) -> str:
    ref = arguments["ref"]
    result = session.context_for_change(ref)
    context = text.context_lines(result, finding, session.dir, here)
    task = arguments.get("task")
    asked = (
        f"The task: {task}"
        if task
        else "The person will say what to change; ask them if they haven't."
    )
    return "\n".join(
        [
            f"Make a change scoped to `{ref}` in this repository's structure, as pernocta "
            "records it. " + asked,
            "",
            "Work within what pernocta knows about it, given below:",
            "",
            "1. Read the requirements it satisfies, linked below: their files, or their "
            "`pernocta://requirement/` resources. Their acceptance criteria say when the "
            "change is done.",
            "2. Change the code listed under `code`. If the change needs code outside it, or "
            "a new element, port or connection, stop and propose that structural change to "
            "the person before making it. Elements you add through `create` or "
            "`use_template` are `proposed`: say so in their `lifecycle_status`.",
            "3. Keep the ports and connections listed working: what the neighbours send, and "
            "what they expect back.",
            "4. Don't break the invariants listed. One that is already violated is the "
            "person's to decide on: say so rather than working around it.",
            f"5. When the code is changed, call `check` with `refs` {json.dumps([ref])} and "
            "compare its findings with those listed here. Fix the ones the change added, or "
            "say why they are expected.",
            "",
            "If something is listed as omitted, ask for it as the line says when you need it.",
            "",
            "```",
            *context,
            "```",
        ]
    )


def _refs(scope: str) -> list[str]:
    return [r for r in re.split(r"[\s,]+", scope) if r]


def _review_drift(
    session: Session, arguments: Mapping[str, str], finding: text.FindingLine, here: Path
) -> str:
    scope = _refs(arguments.get("scope", ""))
    found = sorted(session.check(scope).findings, key=lambda f: _ORDER[f.severity])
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


def _bounded(found: list[Finding], finding: text.FindingLine) -> tuple[list[str], int]:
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


PROMPTS: tuple[Prompt, ...] = (
    Prompt(
        name="scope_change",
        title="Scope a change",
        description=(
            "Change code within one element, with what pernocta knows about it at hand: its "
            "requirements, invariants, findings, ports, neighbours and code."
        ),
        arguments=(
            Argument(
                "ref",
                "The element the change belongs to (a path such as `quakelog.sync`, or an "
                "ID), or a requirement for every element that satisfies it.",
                required=True,
            ),
            Argument("task", "What to change. Without it, the agent asks."),
        ),
        render=_scope_change,
    ),
    Prompt(
        name="review_drift",
        title="Review drift",
        description=(
            "Walk pernocta's findings, most severe first, and propose a fix for each, in the "
            "code or the structure, for you to accept before anything is applied."
        ),
        arguments=(
            Argument(
                "scope",
                "Only the findings on these elements or records, separated by spaces or "
                "commas. Without it, every finding.",
            ),
        ),
        render=_review_drift,
    ),
)
PROMPTS_BY_NAME = {p.name: p for p in PROMPTS}

__all__ = ["FINDINGS_LIMIT", "PROMPTS", "PROMPTS_BY_NAME", "Argument", "Prompt"]
