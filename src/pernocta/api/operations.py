"""Operations and their registration (ADR 0034 §3): the API between pernocta's interface
layer and its operations layer.

An operation slice registers its operations as data: their parameters as JSON Schema,
their result and its schema, their text, whether they write, and what only one interface
uses (`Terminal` for the command line, `Agent` for the MCP server). Each interface presents
every registered operation from that data, and no interface names an operation.

Registering is declaring: a module of the operations package (`pernocta.operations`) lists
what it offers in a module-level `OPERATIONS`, the prompts it offers agents in `PROMPTS`, and
the resources it offers them in `RESOURCES`. `registered()`, `prompts()` and `resources()`
import every such module, in name order (P7), and collect them. No list of operations is
kept anywhere, so adding an operation adds a module, and removing one deletes it. A module
registers cheaply: what an operation needs to run, it imports when it runs.
"""

from __future__ import annotations

import functools
import importlib
import pkgutil
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from pernocta.api.errors import UsageError
from pernocta.problems import Finding

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.api.session import Actor, Session

type Json = dict[str, Any]
type Arguments = Mapping[str, object]
type FindingLine = Callable[[Finding], str]
# An operation's text: its result's lines, given how to show a finding, the project's
# pernocta/ directory and where the person or agent is.
type Lines = Callable[["Result", FindingLine, Path, Path], list[str]]

PACKAGE = "pernocta.operations"


# ---- parameters


@dataclass(frozen=True)
class Param:
    """One argument: its JSON Schema, whether it is required, and its check, which returns
    the value as the operation takes it or raises UsageError.

    For the command line: `positional` makes it an argument rather than an option, `option`
    is the option's name where it isn't the parameter's, and `metavar` names its value in
    help."""

    name: str
    schema: Json
    check: Callable[[str, object], object]
    required: bool = False
    positional: bool = False
    option: str | None = None
    metavar: str | None = None
    flags: bool = False  # an `enum`'s values as flags of their own (`--produces`)

    @property
    def default(self) -> object:
        return self.schema.get("default")

    @property
    def help(self) -> str | None:
        return self.schema.get("description")


def text(name: str, value: object) -> str:
    if not isinstance(value, str):
        raise UsageError(f"`{name}` is a string")
    return value


def texts(name: str, value: object) -> list[str]:
    if not isinstance(value, list | tuple) or not all(
        isinstance(v, str) for v in cast(Iterable[object], value)
    ):
        raise UsageError(f"`{name}` is a list of strings")
    return list(cast(Iterable[str], value))


def count(minimum: int, maximum: int | None = None) -> Callable[[str, object], int]:
    def check(name: str, value: object) -> int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise UsageError(f"`{name}` is an integer")
        if value < minimum or (maximum is not None and value > maximum):
            top = f" to {maximum}" if maximum is not None else " or more"
            raise UsageError(f"`{name}` is {minimum}{top}")
        return value

    return check


def flag(name: str, value: object) -> bool:
    if not isinstance(value, bool):
        raise UsageError(f"`{name}` is true or false")
    return value


def table(name: str, value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise UsageError(f"`{name}` is an object")
    return cast(dict[str, object], value)


def pairs(name: str, value: object) -> dict[str, str]:
    found = table(name, value)
    if not all(isinstance(v, str) for v in found.values()):
        raise UsageError(f"`{name}` maps names to strings")
    return cast(dict[str, str], found)


def codes(name: str, value: object) -> list[str]:
    """Finding codes: a list of strings, each of which may hold several, comma-separated."""
    return [code.strip() for v in texts(name, value) for code in v.split(",") if code.strip()]


def choice(choices: tuple[str, ...]) -> Callable[[str, object], str]:
    def check(name: str, value: object) -> str:
        if value not in choices:
            raise UsageError(f"`{name}` is one of {', '.join(choices)}")
        return cast(str, value)

    return check


REFERENCE = (
    "An ID (E-, P-, C-, I-, T-, V-, R-; any case), an element path (`quakelog.sync`), a port "
    "path (`quakelog.sync:fetch`), a template record (`custom:E-…`, `<pack>:E-…`), "
    "`view:<name>`, or a registry name (`kind:<name>`, `type:<name>`, `domain:<name>`)."
)


# ---- operations


@dataclass
class Invocation:
    """What an operation runs in: the directory it runs in (`-C`, or where the person or the
    server is), as whom, and the project's session, opened the first time it is asked for.
    An operation that needs no project (`init`, `mcp register`) never asks. `say` shows a
    line at once, for an operation that runs until stopped (`export likec4 --serve`)."""

    directory: Path
    actor: Actor
    packs_dir: Path | None = None
    opened: Session | None = None
    say: Callable[[str], None] = lambda line: None  # lines while it runs, before its result

    def session(self) -> Session:
        if self.opened is None:
            from pernocta.api.session import open_project

            self.opened = open_project(self.directory, self.packs_dir)
        return self.opened


@dataclass(frozen=True)
class Terminal:
    """How the command line presents an operation: its command's words (a group, then the
    command: `("pack", "lock")`), its help, whose first sentence is the summary, its exit
    code, from the result and the arguments it was given, whether its text's first line is
    a headline, shown in bold, and the help of its group."""

    command: tuple[str, ...]
    help: str
    exit: Callable[[Result, Json], int] = lambda result, arguments: 0
    headline: bool = False
    group: str | None = None  # the help of the group its words name, if this one says


@dataclass(frozen=True)
class Agent:
    """How the MCP server presents an operation: as a tool."""

    tool: str
    title: str
    description: str
    read_only: bool = True
    destructive: bool = False


@dataclass(frozen=True)
class Operation:
    """One operation, as every interface presents it.

    `result` names its result's schema, among the API's (`pernocta.api.schemas.DEFS`) or the
    ones it adds in `schemas`. `run` takes the invocation and the checked arguments,
    defaults filled in."""

    name: str
    params: tuple[Param, ...]
    result: str
    run: Callable[[Invocation, Json], Result]
    lines: Lines
    notes: Lines | None = None  # what to tell the person besides the result: stderr
    writes: bool = False
    schemas: Mapping[str, Json] = field(default_factory=dict[str, Json])
    terminal: Terminal | None = None
    agent: Agent | None = None

    def param(self, name: str) -> Param:
        return next(p for p in self.params if p.name == name)

    def input_schema(self) -> Json:
        properties = {p.name: p.schema for p in self.params}
        required = [p.name for p in self.params if p.required]
        found: Json = {"type": "object", "properties": properties, "additionalProperties": False}
        if required:
            found["required"] = required
        return found

    def output_schema(self) -> Json:
        """The result's schema, with the definitions it refers to, and nothing else."""
        defs = {**definitions(), **self.schemas}
        needed: dict[str, Json] = {}
        pending = [self.result]
        while pending:
            name = pending.pop()
            if name in needed:
                continue
            needed[name] = defs[name]
            pending.extend(refs(defs[name]))
        top = dict(needed.pop(self.result))
        top["$defs"] = dict(sorted(needed.items()))
        return top

    def checked(self, arguments: Arguments) -> Json:
        """The arguments, checked, with the defaults of those not given. Raises UsageError."""
        names = {p.name for p in self.params}
        unknown = sorted(set(arguments) - names)
        if unknown:
            takes = ", ".join(p.name for p in self.params) or "no arguments"
            raise UsageError(f"{self.name} takes {takes}, not {', '.join(unknown)}")
        given = {n: v for n, v in arguments.items() if v is not None}
        missing = [p.name for p in self.params if p.required and p.name not in given]
        if missing:
            raise UsageError(f"{self.name} needs {', '.join(missing)}")
        found: Json = {p.name: p.default for p in self.params if p.default is not None}
        for name, value in given.items():
            found[name] = self.param(name).check(name, value)
        return found

    def call(self, invocation: Invocation, arguments: Arguments) -> Result:
        """Check the arguments, then run the operation."""
        return self.run(invocation, self.checked(arguments))


def refs(schema: object) -> list[str]:
    """The `$defs` names a schema refers to."""
    found: list[str] = []
    if isinstance(schema, dict):
        for key, value in cast(dict[str, object], schema).items():
            if key == "$ref" and isinstance(value, str) and value.startswith("#/$defs/"):
                found.append(value.removeprefix("#/$defs/"))
            else:
                found += refs(value)
    elif isinstance(schema, list):
        for item in cast(list[object], schema):
            found += refs(item)
    return found


# ---- prompts


@dataclass(frozen=True)
class Argument:
    """One of a prompt's arguments: always text."""

    name: str
    description: str
    required: bool = False


# A prompt's message, from the session, its checked arguments, how to show a finding, and
# where the person or agent is.
type Render = Callable[["Session", Mapping[str, str], FindingLine, Path], str]


@dataclass(frozen=True)
class Prompt:
    """A workflow a person starts (MCP prompts, ADR 0028 §1): one message that says what to
    do and carries what pernocta knows for it. Only the MCP server presents prompts."""

    name: str
    title: str
    description: str
    arguments: tuple[Argument, ...]
    render: Render

    def text(
        self, session: Session, arguments: Mapping[str, str], finding: FindingLine, here: Path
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


# ---- resources


@dataclass(frozen=True)
class Listed:
    """A resource as the server lists it: its URI, a name and, if it has one, a title."""

    uri: str
    name: str
    title: str | None = None


# A resource's text, from the session, its URI, and the values of its template's variables
# in that URI.
type Read = Callable[["Session", str, Mapping[str, str]], str]
# The resources a template names now, for the server to list.
type Listing = Callable[["Session"], list[Listed]]

_VARIABLE = re.compile(r"\{([a-z_]+)\}")


@dataclass(frozen=True)
class Resource:
    """What a URI names (MCP resources, api.md §5), read from the project as `media_type`:
    one URI (`pernocta://findings`), or each URI of a template (`pernocta://element/{id}`,
    RFC 6570 level 1, each variable one path segment). `listed` gives the URIs a template
    names now, for the server to list (requirements, views); `forms`, the other media types
    it can be read as. Only the MCP server presents resources."""

    uri: str
    name: str
    description: str
    media_type: str
    read: Read
    listed: Listing | None = None
    forms: Mapping[str, Read] = field(default_factory=lambda: {})

    @property
    def template(self) -> bool:
        return _VARIABLE.search(self.uri) is not None

    def values(self, uri: str) -> dict[str, str] | None:
        """The variables' values if this resource names `uri`, else None."""
        pattern = "".join(
            re.escape(part) if n % 2 == 0 else f"(?P<{part}>[^/\\s]+)"
            for n, part in enumerate(_VARIABLE.split(self.uri))
        )
        found = re.fullmatch(pattern, uri)
        return None if found is None else found.groupdict()


# ---- registration


def _declared(package: str, attribute: str) -> list[Any]:
    """What the modules of `package` declare in `attribute`, module by module in name order."""
    root = importlib.import_module(package)
    found: list[Any] = []
    for module in sorted(pkgutil.iter_modules(root.__path__), key=lambda m: m.name):
        declared = getattr(importlib.import_module(f"{package}.{module.name}"), attribute, ())
        found += cast(Iterable[Any], declared)
    return found


@functools.cache
def registered(package: str = PACKAGE) -> tuple[Operation, ...]:
    """Every operation the modules of `package` declare in `OPERATIONS`, by name. Raises
    ValueError when two claim one name, command or tool."""
    found = cast(list[Operation], _declared(package, "OPERATIONS"))
    _unique("operation", [o.name for o in found])
    _unique("command", [" ".join(o.terminal.command) for o in found if o.terminal])
    _unique("tool", [o.agent.tool for o in found if o.agent])
    return tuple(sorted(found, key=lambda o: o.name))


@functools.cache
def prompts(package: str = PACKAGE) -> tuple[Prompt, ...]:
    """Every prompt the modules of `package` declare in `PROMPTS`, by name. Raises
    ValueError when two claim one name."""
    found = cast(list[Prompt], _declared(package, "PROMPTS"))
    _unique("prompt", [p.name for p in found])
    return tuple(sorted(found, key=lambda p: p.name))


@functools.cache
def resources(package: str = PACKAGE) -> tuple[Resource, ...]:
    """Every resource the modules of `package` declare in `RESOURCES`, by URI. Raises
    ValueError when two claim one URI or name."""
    found = cast(list[Resource], _declared(package, "RESOURCES"))
    _unique("resource", [r.uri for r in found])
    _unique("resource name", [r.name for r in found])
    return tuple(sorted(found, key=lambda r: r.uri))


def _unique(what: str, names: list[str]) -> None:
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise ValueError(f"more than one slice registers the {what} {', '.join(repeated)}")


@functools.cache
def definitions(package: str = PACKAGE) -> Mapping[str, Json]:
    """The API's result schemas with those registered operations add: made once per process,
    from what is registered, and never written to disk, so no file lists the slices. Read
    only: it is shared."""
    from pernocta.api import schemas

    found = dict(schemas.DEFS)
    for operation in registered(package):
        for name, schema in operation.schemas.items():
            if name in found and found[name] != schema:
                raise ValueError(f"operation {operation.name} redefines the schema {name}")
            found[name] = schema
    return MappingProxyType(found)
