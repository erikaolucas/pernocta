"""The MCP server's tools (ADR 0028 §1, api.md §8): each registered operation the server
presents (ADR 0034 §3, `pernocta.api.operations`) is a tool, with its parameters' schemas as
the input schema, its result's as the output schema, and the same text the command line
prints. Writes are an agent's: the actor is the client's name, with the model if the agent
says it, through the `model` argument every write tool gains here.

Pure: nothing here knows the SDK, so tools are tested by calling them on a session.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pernocta import text
from pernocta.api import operations as registration
from pernocta.api.errors import UsageError
from pernocta.api.results import (
    Result,
)
from pernocta.api.session import Actor, Session

type Json = dict[str, Any]
type Arguments = Mapping[str, object]


@dataclass(frozen=True)
class Param:
    """One argument: its JSON Schema, whether it is required, and its check."""

    schema: Json
    check: Callable[[str, object], object]
    required: bool = False


MODEL = Param(
    {
        "type": "string",
        "description": "The model you are, recorded with the change as who wrote it "
        "(`claude-opus-5-5`, for example).",
    },
    registration.text,
)


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    params: Mapping[str, Param]
    result: str  # its schema in `pernocta.api.schemas.DEFS`
    run: Callable[[Session, Json, Actor], Result]
    lines: Callable[[Result, text.FindingLine, Path, Path], list[str]]  # pernocta/, here
    read_only: bool = True
    destructive: bool = False
    defaults: Mapping[str, object] = field(default_factory=dict[str, object])
    schemas: Mapping[str, Json] = field(default_factory=dict[str, Json])  # a registration's own

    def input_schema(self) -> Json:
        properties = {name: param.schema for name, param in self.params.items()}
        required = [name for name, param in self.params.items() if param.required]
        found: Json = {"type": "object", "properties": properties, "additionalProperties": False}
        if required:
            found["required"] = required
        return found

    def output_schema(self) -> Json:
        """The result's schema, with the definitions it refers to, and nothing else."""
        defs = {**registration.definitions(), **self.schemas}
        needed: dict[str, Json] = {}
        pending = [self.result]
        while pending:
            name = pending.pop()
            if name in needed:
                continue
            needed[name] = defs[name]
            pending.extend(registration.refs(defs[name]))
        top = dict(needed.pop(self.result))
        top["$defs"] = dict(sorted(needed.items()))
        return top

    def call(self, session: Session, arguments: Arguments, client: str | None = None) -> Result:
        """Check the arguments, then run the operation as the agent `client` names (the MCP
        client's name). Raises UsageError for bad ones."""
        unknown = sorted(set(arguments) - set(self.params))
        if unknown:
            takes = ", ".join(self.params) or "no arguments"
            raise UsageError(f"{self.name} takes {takes}, not {', '.join(unknown)}")
        missing = [n for n, p in self.params.items() if p.required and n not in arguments]
        if missing:
            raise UsageError(f"{self.name} needs {', '.join(missing)}")
        checked: Json = dict(self.defaults)
        for name, value in arguments.items():
            if value is not None:
                checked[name] = self.params[name].check(name, value)
        actor = Actor("agent", client or "unknown", checked.pop("model", None))
        return self.run(session, checked, actor)


def presented(operation: registration.Operation) -> Tool:
    """A registered operation as a tool, from what it registers for the MCP server."""
    agent = operation.agent
    assert agent is not None
    params = {p.name: Param(p.schema, p.check, p.required) for p in operation.params}
    if operation.writes:
        params["model"] = MODEL  # who wrote it: the server's own concern, as the actor

    def lines(
        result: Result, finding: text.FindingLine, pernocta_dir: Path, here: Path
    ) -> list[str]:
        notes = operation.notes(result, finding, pernocta_dir, here) if operation.notes else []
        return [*operation.lines(result, finding, pernocta_dir, here), *notes]

    return Tool(
        name=agent.tool,
        title=agent.title,
        description=agent.description,
        params=params,
        result=operation.result,
        run=lambda session, arguments, actor: operation.run(
            registration.Invocation(session.dir.parent, actor, opened=session), arguments
        ),
        lines=lines,
        read_only=agent.read_only,
        destructive=agent.destructive,
        defaults={p.name: p.default for p in operation.params if p.default is not None},
        schemas=operation.schemas,
    )


def tools(package: str = registration.PACKAGE) -> tuple[Tool, ...]:
    """The tools written here, then those of the operations registered in `package`."""
    found = tuple(presented(o) for o in registration.registered(package) if o.agent)
    names = [tool.name for tool in found]
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise ValueError(f"tools registered and written by hand: {', '.join(repeated)}")
    return found


TOOLS = tools()
TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}
