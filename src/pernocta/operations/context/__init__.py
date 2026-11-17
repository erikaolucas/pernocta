"""`pernocta context` and the MCP tool `context_for_change` (api.md §4.16, ADR 0028 §2): what
a change to an element, a requirement's elements or a view's needs, in one bounded result;
and the MCP prompt `scope_change`, a change with that context in hand."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.api.session import Session


def _run(invocation: operations.Invocation, a: operations.Json) -> Result:
    from pernocta.operations.context import work

    return work.context_for_change(invocation.session(), a["ref"], a["limit"])


def _lines(
    result: Result, finding: operations.FindingLine, pernocta_dir: Path, here: Path
) -> list[str]:
    from pernocta.operations.context import text, work

    return text.context_lines(cast(work.ContextResult, result), finding, pernocta_dir, here)


def _scope_change(
    session: Session, arguments: Mapping[str, str], finding: operations.FindingLine, here: Path
) -> str:
    from pernocta.operations.context import text, work

    ref = arguments["ref"]
    result = work.context_for_change(session, ref)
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


_SCHEMAS: dict[str, schemas.Schema] = {
    "Section": schemas.obj(
        "Section", slug=schemas.STRING, text=schemas.STRING, line=schemas.INTEGER
    ),
    "RequirementLink": schemas.obj_of(
        "RequirementLink",
        {
            "id": schemas.STRING,
            "uri": schemas.STRING,
            "title": schemas.nullable(schemas.STRING),
            "kind": schemas.nullable(schemas.STRING),
            "file": schemas.nullable(schemas.STRING),
            "sections": schemas.array(schemas.ref("Section")),
        },
    ),
    "RequirementFocus": schemas.obj_of(
        "RequirementFocus",
        {
            "id": schemas.STRING,
            "uri": schemas.STRING,
            "title": schemas.nullable(schemas.STRING),
            "kind": schemas.nullable(schemas.STRING),
            "file": schemas.nullable(schemas.STRING),
            "sections": schemas.array(schemas.ref("Section")),
            "parent": schemas.nullable(schemas.ref("RequirementLink")),
            "children": schemas.array(schemas.ref("RequirementLink")),
        },
    ),
    "InvariantStatement": schemas.obj(
        "InvariantStatement",
        ref=schemas.ref("RefObject"),
        relation={"enum": ["names it", "same graph"]},
        status={"enum": ["holds", "possibly violated", "violated"]},
        statement=schemas.STRING,
    ),
    "PortSummary": schemas.obj(
        "PortSummary",
        optional={"kinds": schemas.OBJECT, "type": schemas.OBJECT, "description": schemas.STRING},
        ref=schemas.ref("RefObject"),
        direction={"enum": ["produces", "consumes"]},
    ),
    "PortContext": schemas.obj(
        "PortContext",
        optional={"kinds": schemas.OBJECT, "type": schemas.OBJECT, "description": schemas.STRING},
        ref=schemas.ref("RefObject"),
        direction={"enum": ["produces", "consumes"]},
        connections=schemas.array(
            schemas.obj(
                "ConnectionEnd", ref=schemas.ref("RefObject"), peer=schemas.ref("RefObject")
            )
        ),
    ),
    "Neighbour": schemas.obj(
        "Neighbour",
        optional={"description": schemas.STRING},
        ref=schemas.ref("RefObject"),
        lifecycle_status=schemas.nullable(schemas.STRING),
        ports=schemas.array(schemas.ref("PortSummary")),
    ),
    "TemplateFollowed": schemas.obj(
        "TemplateFollowed",
        of=schemas.ref("RefObject"),
        instance=schemas.STRING,
        template=schemas.nullable(schemas.STRING),
        **{"with": schemas.array(schemas.ref("RefObject"))},
    ),
    "ElementContext": schemas.obj(
        "ElementContext",
        ref=schemas.ref("RefObject"),
        record=schemas.OBJECT,
        parent=schemas.nullable(schemas.ref("RefObject")),
        requirements=schemas.array(schemas.ref("RequirementLink")),
        invariants=schemas.array(schemas.ref("InvariantStatement")),
        findings=schemas.array(schemas.ref("Finding")),
        ports=schemas.array(schemas.ref("PortContext")),
        neighbours=schemas.array(schemas.ref("Neighbour")),
        code=schemas.array(schemas.OBJECT),
        templates=schemas.array(schemas.ref("TemplateFollowed")),
        children=schemas.array(schemas.ref("RefObject")),
    ),
    "Omitted": schemas.obj(
        "Omitted",
        element=schemas.nullable(schemas.ref("RefObject")),
        what=schemas.STRING,
        count=schemas.INTEGER,
        refs=schemas.array(schemas.ref("RefObject")),
        ask=schemas.STRING,
    ),
    "ContextResult": schemas.result(
        "ContextResult",
        ref=schemas.ref("RefObject"),
        limit=schemas.INTEGER,
        size=schemas.INTEGER,
        requirement=schemas.nullable(schemas.ref("RequirementFocus")),
        elements=schemas.array(schemas.ref("ElementContext")),
        omitted=schemas.array(schemas.ref("Omitted")),
    ),
}


OPERATIONS = (
    operations.Operation(
        name="context",
        params=(
            operations.Param(
                "ref",
                {
                    **schemas.STRING,
                    "description": "An element, a requirement or a view. " + operations.REFERENCE,
                },
                operations.text,
                required=True,
                positional=True,
                metavar="REF",
            ),
            operations.Param(
                "limit",
                {
                    **schemas.INTEGER,
                    "minimum": 2_000,
                    "default": 30_000,
                    "description": "At most this many characters of JSON; what doesn't fit is "
                    "listed as omitted.",
                },
                operations.count(2_000),
            ),
        ),
        result="ContextResult",
        schemas=_SCHEMAS,
        run=_run,
        lines=_lines,
        terminal=operations.Terminal(
            ("context",),
            "What a change to REF needs: an element, a requirement's elements, or a view's, "
            "with their requirements, invariants, findings, ports, neighbours, code and "
            "templates.",
            headline=True,
        ),
        agent=operations.Agent(
            "context_for_change",
            "Context for a change",
            "Everything a change to one element needs, in one call: its record; the "
            "requirements it satisfies, as links to their files and sections (read a file "
            "when you need its text); the invariants it takes part in, stated as sentences "
            "with whether they hold; the findings on it; its ports with their connections; "
            "its neighbours' ports, the interfaces the change must keep working with; where "
            "its code is, with line ranges; the templates it follows; and its children. Give "
            "a requirement to get this for each element that satisfies it, or a view for each "
            "element it draws. Call it before changing code. The result stays within "
            "`limit` characters of JSON, and lists what it left out and how to ask for it.",
        ),
    ),
)

PROMPTS = (
    operations.Prompt(
        name="scope_change",
        title="Scope a change",
        description=(
            "Change code within one element, with what pernocta knows about it at hand: its "
            "requirements, invariants, findings, ports, neighbours and code."
        ),
        arguments=(
            operations.Argument(
                "ref",
                "The element the change belongs to (a path such as `quakelog.sync`, or an "
                "ID), or a requirement for every element that satisfies it.",
                required=True,
            ),
            operations.Argument("task", "What to change. Without it, the agent asks."),
        ),
        render=_scope_change,
    ),
)
