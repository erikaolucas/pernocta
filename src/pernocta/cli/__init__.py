"""The `pernocta` command line (docs/spec/cli.md): a thin client of `pernocta.api`.

Every command is one API operation. With `--format json` it prints the operation's result
as JSON; otherwise text for people. Exit codes: 0 fine, 1 errors among `check`'s findings
(or a non-canonical file for `format --check`), 2 a usage error or a project that can't
be loaded.
"""

from __future__ import annotations

import getpass
import json
import os
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn, cast

import click

from pernocta import api
from pernocta.api.results import Result, counted, counts
from pernocta.store.problems import Finding, Location

FORMATS = click.Choice(["text", "json"])
COLOURS = {"error": "red", "warning": "yellow", "info": "cyan"}


@dataclass(frozen=True)
class _Options:
    directory: Path | None
    packs_dir: Path | None

    def session(self) -> api.Session:
        return api.open_project(self.directory, self.packs_dir)

    @property
    def here(self) -> Path:
        """Where the command runs, as git's `-C` means it: paths are shown from here."""
        return (self.directory or Path.cwd()).resolve()


def _colour() -> bool | None:
    """No colour when `NO_COLOR` is set; otherwise Click decides (only on a terminal)."""
    return False if os.environ.get("NO_COLOR") else None


def _actor() -> api.Actor:
    return api.Actor("person", getpass.getuser() or "unknown")


def _fail(error: api.PernoctaError, output: str) -> NoReturn:
    if output == "json":
        click.echo(json.dumps(error.to_json(), indent=2, ensure_ascii=False))
    else:
        click.echo(f"pernocta: {error.message}", err=True, color=_colour())
        if isinstance(error, api.ProjectLoadError):
            for problem in error.problems:
                click.echo(f"  {problem}", err=True, color=_colour())
    sys.exit(2)


def _run[R](output: str, operation: Callable[[], R]) -> R:
    try:
        return operation()
    except api.PernoctaError as error:
        _fail(error, output)


def _json(result: Result) -> None:
    click.echo(json.dumps(result.to_json(), indent=2, ensure_ascii=False))


def _codes(values: Iterable[str]) -> set[str]:
    return {code.strip() for value in values for code in value.split(",") if code.strip()}


# ---- text


def _where(location: Location, pernocta_dir: Path, here: Path) -> str:
    """`file:line`, the file relative to where the command runs if it is the project's."""
    if location.file is None:
        return "pernocta"
    path = location.file
    candidate = pernocta_dir / path
    shown = os.path.relpath(candidate, here) if candidate.exists() else path.as_posix()
    return f"{shown}:{location.line}" if location.line is not None else shown


def _finding_line(finding: Finding, pernocta_dir: Path, here: Path) -> str:
    where = _where(finding.location, pernocta_dir, here)
    record = finding.location.record
    field = finding.location.field
    target = "" if record is None else f" [{record}{'.' + field if field else ''}]"
    severity = click.style(str(finding.severity), fg=COLOURS.get(str(finding.severity)))
    return f"{where}: {severity} {finding.code}{target} {finding.message}"


def _echo(text: str = "") -> None:
    click.echo(text, color=_colour())


def _shown(ref: dict[str, Any]) -> str:
    path = ref.get("path")
    where = "" if ref.get("context") == "model" else f"{ref.get('context')}:"
    return f"{path} ({where}{ref['id']})" if path else f"{where}{ref['id']}"


# ---- commands


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "-C",
    "directory",
    type=click.Path(file_okay=False, path_type=Path),
    help="Look for the project from this directory instead of the current one.",
)
@click.option(
    "--packs-dir",
    type=click.Path(file_okay=False, path_type=Path),
    envvar="PERNOCTA_PACKS_DIR",
    help="Where packs are installed (default: the user-global packs directory).",
)
@click.version_option(package_name="pernocta")
@click.pass_context
def main(context: click.Context, directory: Path | None, packs_dir: Path | None) -> None:
    """pernocta: requirements, structure and code, linked."""
    context.obj = _Options(directory, packs_dir)


@main.command()
@click.argument("directory", required=False, type=click.Path(file_okay=False, path_type=Path))
@click.option("--name", default="project", show_default=True, help="The project's name.")
@click.pass_obj
def init(options: _Options, directory: Path | None, name: str) -> None:
    """Create a new, empty project in DIRECTORY (default: here, or -C)."""
    target = directory or options.directory or Path.cwd()
    result = _run("text", lambda: api.init(target, name, _actor()))
    for path in result.written:
        click.echo(f"created {target / path}", err=True)


@main.command()
@click.argument("refs", nargs=-1)
@click.option("--format", "output", type=FORMATS, default="text", show_default=True)
@click.option(
    "--select-findings",
    multiple=True,
    metavar="CODES",
    help="Show only these finding codes, comma-separated (repeatable).",
)
@click.option(
    "--ignore-findings",
    multiple=True,
    metavar="CODES",
    help="Leave out these finding codes, comma-separated (repeatable).",
)
@click.pass_obj
def check(
    options: _Options,
    refs: tuple[str, ...],
    output: str,
    select_findings: tuple[str, ...],
    ignore_findings: tuple[str, ...],
) -> None:
    """Report every finding, limited to REFS if given. Fails on errors only."""
    session = _run(output, options.session)
    result = _run(
        output,
        lambda: session.check(refs, _codes(select_findings), _codes(ignore_findings)),
    )
    if output == "json":
        _json(result)
    else:
        for finding in result.findings:
            _echo(_finding_line(finding, session.dir, options.here))
        if result.findings:
            _echo()
            _echo(counted(counts(result.findings)))
        else:
            _echo("no findings")
    sys.exit(1 if result.failed else 0)


@main.command()
@click.argument("ref")
@click.option("--depth", default=1, show_default=True, type=click.IntRange(min=0))
@click.option("--format", "output", type=FORMATS, default="text", show_default=True)
@click.pass_obj
def show(options: _Options, ref: str, depth: int, output: str) -> None:
    """Show one record (an ID, path or template reference) and its neighbourhood."""
    session = _run(output, options.session)
    result = _run(output, lambda: session.get(ref, depth))
    if output == "json":
        _json(result)
        return
    _echo(click.style(result.ref.summary(), bold=True))
    for key, value in result.record.items():
        _echo(f"  {key} = {json.dumps(value, ensure_ascii=False)}")
    for section, entries in result.neighbourhood.items():
        _show_section(section, entries)
    if result.findings:
        _echo()
        for finding in result.findings:
            _echo(_finding_line(finding, session.dir, options.here))


def _show_section(section: str, entries: Any) -> None:
    if not entries:
        return
    _echo()
    _echo(f"{section}:")
    if isinstance(entries, dict):
        for key, value in cast(dict[str, Any], entries).items():
            _echo(f"  {key}: {json.dumps(value, ensure_ascii=False)}")
    elif isinstance(entries, list):
        for entry in cast(list[Any], entries):
            _echo(f"  {_entry(entry)}")
    else:
        _echo(f"  {_entry(entries)}")


def _entry(entry: Any) -> str:
    """One neighbourhood entry on a line: references by path and ID, then the rest."""
    if not isinstance(entry, dict):
        return str(entry)
    fields = cast(dict[str, Any], entry)
    if "record_type" in fields:  # a reference object
        return _shown(fields)
    parts: list[str] = []
    for key, value in fields.items():
        if isinstance(value, dict) and "record_type" in value:
            shown = _shown(cast(dict[str, Any], value))
            parts.append(shown if key == "ref" else f"{key} {shown}")
        elif isinstance(value, list) and value:
            inner = "; ".join(_entry(v) for v in cast(list[Any], value))
            parts.append(f"{key}: {inner}")
        elif value not in (None, [], {}):
            parts.append(f"{key}: {value}")
    return ", ".join(parts)


@main.command("format")
@click.option("--check", "check_only", is_flag=True, help="Write nothing; fail if not canonical.")
@click.pass_obj
def format_command(options: _Options, check_only: bool) -> None:
    """Rewrite the model and template files in canonical form."""
    session = _run("text", options.session)
    result = _run("text", lambda: session.format(check_only, _actor()))
    for path in result.rewritten:
        click.echo(f"{'not canonical' if check_only else 'rewrote'}: {path}")
    if result.canonical:
        click.echo("every file is canonical", err=True)
    sys.exit(1 if check_only and not result.canonical else 0)


@main.group()
def pack() -> None:
    """The packs a project uses."""


@pack.command("lock")
@click.pass_obj
def pack_lock(options: _Options) -> None:
    """Pin the packs to the newest installed versions that fit, in packs.lock."""
    session = _run("text", options.session)
    result = _run("text", lambda: session.lock(_actor()))
    for entry in result.locked:
        click.echo(f"{entry.id} {entry.version}")
    for finding in result.findings:
        _echo(_finding_line(finding, session.dir, options.here))
    click.echo("packs.lock written" if result.changed else "packs.lock unchanged", err=True)
    sys.exit(1 if result.failed else 0)


@pack.command("install")
@click.argument("source", type=click.Path(file_okay=False, exists=True, path_type=Path))
@click.option("--force", is_flag=True, help="Replace a different pack installed as this version.")
@click.option("--format", "output", type=FORMATS, default="text", show_default=True)
@click.pass_obj
def pack_install(options: _Options, source: Path, force: bool, output: str) -> None:
    """Install the pack in SOURCE (the directory holding its pack.toml) for every project."""
    result = _run(output, lambda: api.install_pack(source, options.packs_dir, force))
    if output == "json":
        _json(result)
        return
    click.echo(result.summary())
    if not result.already:
        if (result.path / "code").is_dir():
            click.echo(
                "the pack has code: installing it means trusting it (pack-api.md §2)", err=True
            )
        click.echo("projects use it after `pernocta pack lock`", err=True)


@pack.command("fetch")
@click.option("--format", "output", type=FORMATS, default="text", show_default=True)
@click.pass_obj
def pack_fetch(options: _Options, output: str) -> None:
    """Download the grammars the project's packs read. Only this command uses the network."""
    session = _run(output, options.session)
    result = _run(output, session.fetch)
    if output == "json":
        _json(result)
        return
    for name in result.fetched:
        click.echo(f"fetched {name}")
    for name in result.present:
        click.echo(f"already fetched {name}")
    click.echo(result.source if result.fetched or result.present else result.summary(), err=True)


@pack.command("list")
@click.option("--format", "output", type=FORMATS, default="text", show_default=True)
@click.pass_obj
def pack_list(options: _Options, output: str) -> None:
    """The packs the project lists or needs, and their versions."""
    session = _run(output, options.session)
    result = _run(output, session.packs)
    if output == "json":
        _json(result)
        return
    for status in result.packs:
        installed = ", ".join(status.installed) or "none"
        state = "current" if status.current else "not current"
        _echo(
            f"{status.id}  range {status.range or '(required by a pack)'}  "
            f"locked {status.locked or 'no'}  installed {installed}  {state}"
        )
    if not result.packs:
        _echo("no packs")


@main.group()
def req() -> None:
    """Requirements: Markdown files in pernocta/requirements/."""


@req.command("new")
@click.argument("title")
@click.option(
    "--kind",
    required=True,
    type=click.Choice(["functional", "quality", "constraint", "external"]),
    help="What kind of requirement it is (record-format §7.1).",
)
@click.option("--parent", metavar="REF", help="The requirement it refines.")
@click.option("--format", "output", type=FORMATS, default="text", show_default=True)
@click.pass_obj
def req_new(options: _Options, title: str, kind: str, parent: str | None, output: str) -> None:
    """Create a requirement titled TITLE, with an empty body to write."""
    session = _run(output, options.session)
    result = _run(output, lambda: session.new_requirement(title, kind, parent, _actor()))
    if output == "json":
        _json(result)
        return
    click.echo(os.path.relpath(session.dir / result.file, options.here))
    click.echo(f"created requirement {result.id}", err=True)


# ---- authoring (cli.md §5.7)

LIFECYCLE = click.Choice(list(api.LIFECYCLE))
FIELDS_HELP = "Fields as a JSON object in the record's shape (api.md §4.3)."


def _fields(raw: str | None, **options: object) -> dict[str, object]:
    """`--fields` as a JSON object, with the options given on top of it."""
    fields: dict[str, object] = {}
    if raw is not None:
        try:
            loaded: object = json.loads(raw)
        except json.JSONDecodeError as error:
            raise click.BadParameter(f"not JSON: {error}", param_hint="--fields") from error
        if not isinstance(loaded, dict):
            raise click.BadParameter("a JSON object", param_hint="--fields")
        fields.update(cast(dict[str, object], loaded))
    for name, value in options.items():
        if value is None or value == ():
            continue
        if name == "kinds":
            value = {"exact": list(cast(tuple[str, ...], value))}
        elif name == "type":
            value = {"exact": value}
        elif isinstance(value, tuple):
            value = list(cast(tuple[object, ...], value))
        fields[name] = value
    return fields


def _wrote(
    options: _Options, output: str, operation: Callable[[api.Session], api.WriteResult]
) -> None:
    session = _run(output, options.session)
    result = _run(output, lambda: operation(session))
    if output == "json":
        _json(result)
        return
    for verb, refs in (
        ("created", result.created),
        ("updated", result.updated),
        ("removed", result.removed),
    ):
        for ref in refs:
            _echo(f"{verb} {ref.summary()}")
    for heading, findings in (
        ("added", result.findings_added),
        ("resolved", result.findings_resolved),
    ):
        if findings:
            _echo()
            _echo(f"findings {heading}:")
            for finding in findings:
                _echo(f"  {_finding_line(finding, session.dir, options.here)}")
    for path in result.files:
        click.echo(
            f"wrote {path}" if (session.dir / path).exists() else f"removed {path}", err=True
        )


def _fields_option(command: Callable[..., Any]) -> Callable[..., Any]:
    return click.option("--fields", "fields_json", metavar="JSON", help=FIELDS_HELP)(command)


def _format_option(command: Callable[..., Any]) -> Callable[..., Any]:
    return click.option("--format", "output", type=FORMATS, default="text", show_default=True)(
        command
    )


def _context_option(command: Callable[..., Any]) -> Callable[..., Any]:
    return click.option(
        "--context",
        type=click.Choice(["model", "custom"]),
        default="model",
        show_default=True,
        help="Write into the model, or the project's templates.",
    )(command)


def _unset_option(command: Callable[..., Any]) -> Callable[..., Any]:
    return click.option(
        "--unset", multiple=True, metavar="FIELD", help="Remove a field (repeatable)."
    )(command)


@main.group()
def element() -> None:
    """Elements: add, edit, move, bind and remove."""


@element.command("add")
@click.argument("name")
@click.option("--parent", "parents", multiple=True, metavar="REF", help="A parent (repeatable).")
@click.option("--kind", "kinds", multiple=True, help="One of its kinds, exactly (repeatable).")
@click.option("--lifecycle-status", type=LIFECYCLE)
@click.option("--bind", "binds", multiple=True, metavar="BINDING", help="A binding (repeatable).")
@click.option("--satisfies", multiple=True, metavar="REQ", help="A requirement (repeatable).")
@click.option("--view", "view_ref", metavar="VIEW", help="The view to place it in.")
@click.option("--at", nargs=2, type=int, metavar="X Y", help="Where, in that view's scene.")
@_context_option
@_fields_option
@_format_option
@click.pass_obj
def element_add(
    options: _Options,
    name: str,
    parents: tuple[str, ...],
    kinds: tuple[str, ...],
    lifecycle_status: str | None,
    binds: tuple[str, ...],
    satisfies: tuple[str, ...],
    view_ref: str | None,
    at: tuple[int, int] | None,
    context: str,
    fields_json: str | None,
    output: str,
) -> None:
    """Create an element called NAME, placed in VIEW or in its parent's primary view."""
    fields = _fields(
        fields_json,
        name=name,
        parents=parents,
        kinds=kinds,
        lifecycle_status=lifecycle_status,
        binds=binds,
        satisfies=satisfies,
    )
    _wrote(
        options,
        output,
        lambda s: s.create("element", fields, context, _actor(), view=view_ref, at=at or None),
    )


@element.command("edit")
@click.argument("ref")
@click.option("--name")
@click.option("--kind", "kinds", multiple=True, help="One of its kinds, exactly (repeatable).")
@click.option("--lifecycle-status", type=LIFECYCLE)
@click.option("--satisfies", multiple=True, metavar="REQ", help="A requirement (repeatable).")
@_unset_option
@_fields_option
@_format_option
@click.pass_obj
def element_edit(
    options: _Options,
    ref: str,
    name: str | None,
    kinds: tuple[str, ...],
    lifecycle_status: str | None,
    satisfies: tuple[str, ...],
    unset: tuple[str, ...],
    fields_json: str | None,
    output: str,
) -> None:
    """Change the fields of the element REF."""
    fields = _fields(
        fields_json, name=name, kinds=kinds, lifecycle_status=lifecycle_status, satisfies=satisfies
    )
    _wrote(options, output, lambda s: s.update(ref, fields, unset, _actor()))


@element.command("move")
@click.argument("ref")
@click.option("--parent", "parents", multiple=True, metavar="REF", help="A parent (repeatable).")
@click.option("--top-level", is_flag=True, help="Give it no parent.")
@_format_option
@click.pass_obj
def element_move(
    options: _Options, ref: str, parents: tuple[str, ...], top_level: bool, output: str
) -> None:
    """Replace the parents of the element REF."""
    if bool(parents) == top_level:
        raise click.UsageError("give --parent (one or more), or --top-level")
    if top_level:
        _wrote(options, output, lambda s: s.update(ref, unset=["parents"], actor=_actor()))
    else:
        _wrote(options, output, lambda s: s.update(ref, {"parents": list(parents)}, actor=_actor()))


@element.command("bind")
@click.argument("ref")
@click.argument("bindings", nargs=-1, required=True)
@click.option("--remove", is_flag=True, help="Remove these bindings instead.")
@_format_option
@click.pass_obj
def element_bind(
    options: _Options, ref: str, bindings: tuple[str, ...], remove: bool, output: str
) -> None:
    """Add BINDINGS to the element REF (`path:<glob>`, `<language>:<symbol>`)."""

    def change(session: api.Session) -> api.WriteResult:
        current = cast(list[str], session.get(ref, depth=0).record.get("binds", []))
        wanted = set(current) - set(bindings) if remove else set(current) | set(bindings)
        if not wanted:
            return session.update(ref, unset=["binds"], actor=_actor())
        return session.update(ref, {"binds": sorted(wanted)}, actor=_actor())

    _wrote(options, output, change)


@element.command("remove")
@click.argument("ref")
@_format_option
@click.pass_obj
def element_remove(options: _Options, ref: str, output: str) -> None:
    """Remove the element REF, with its ports and their connections."""
    _wrote(options, output, lambda s: s.remove(ref, _actor()))


@main.group()
def port() -> None:
    """Ports: add, edit and remove."""


@port.command("add")
@click.argument("element_ref", metavar="ELEMENT")
@click.argument("name")
@click.option("--produces", "direction", flag_value="produces", help="An output.")
@click.option("--consumes", "direction", flag_value="consumes", help="An input.")
@click.option("--kind", "kinds", multiple=True, help="One of its kinds, exactly (repeatable).")
@click.option("--type", "type_", metavar="TYPE", help="Its type, exactly.")
@_context_option
@_fields_option
@_format_option
@click.pass_obj
def port_add(
    options: _Options,
    element_ref: str,
    name: str,
    direction: str | None,
    kinds: tuple[str, ...],
    type_: str | None,
    context: str,
    fields_json: str | None,
    output: str,
) -> None:
    """Create a port called NAME on ELEMENT."""
    if direction is None:
        raise click.UsageError("give --produces or --consumes")
    fields = _fields(
        fields_json, element=element_ref, name=name, direction=direction, kinds=kinds, type=type_
    )
    _wrote(options, output, lambda s: s.create("port", fields, context, _actor()))


@port.command("edit")
@click.argument("ref")
@click.option("--name")
@click.option("--kind", "kinds", multiple=True, help="One of its kinds, exactly (repeatable).")
@click.option("--type", "type_", metavar="TYPE", help="Its type, exactly.")
@_unset_option
@_fields_option
@_format_option
@click.pass_obj
def port_edit(
    options: _Options,
    ref: str,
    name: str | None,
    kinds: tuple[str, ...],
    type_: str | None,
    unset: tuple[str, ...],
    fields_json: str | None,
    output: str,
) -> None:
    """Change the fields of the port REF."""
    fields = _fields(fields_json, name=name, kinds=kinds, type=type_)
    _wrote(options, output, lambda s: s.update(ref, fields, unset, _actor()))


@port.command("remove")
@click.argument("ref")
@_format_option
@click.pass_obj
def port_remove(options: _Options, ref: str, output: str) -> None:
    """Remove the port REF, with its connections."""
    _wrote(options, output, lambda s: s.remove(ref, _actor()))


@main.command()
@click.argument("from_port", metavar="FROM")
@click.argument("to_port", metavar="TO")
@click.option("--kind", "kinds", multiple=True, help="One of its kinds, exactly (repeatable).")
@click.option("--type", "type_", metavar="TYPE", help="Its type, exactly.")
@click.option("--phase", type=click.Choice(["build", "load", "run"]))
@_context_option
@_fields_option
@_format_option
@click.pass_obj
def link(
    options: _Options,
    from_port: str,
    to_port: str,
    kinds: tuple[str, ...],
    type_: str | None,
    phase: str | None,
    context: str,
    fields_json: str | None,
    output: str,
) -> None:
    """Connect the port FROM to the port TO."""
    fields = _fields(fields_json, kinds=kinds, type=type_, phase=phase)
    fields["from"], fields["to"] = from_port, to_port
    _wrote(options, output, lambda s: s.create("connection", fields, context, _actor()))


@main.command()
@click.argument("refs", nargs=-1, required=True, metavar="CONNECTION | FROM TO")
@_format_option
@click.pass_obj
def unlink(options: _Options, refs: tuple[str, ...], output: str) -> None:
    """Remove a connection, or every connection from the port FROM to the port TO."""
    if len(refs) == 1:
        _wrote(options, output, lambda s: s.remove(refs[0], _actor()))
        return
    if len(refs) != 2:
        raise click.UsageError("give one connection, or two ports")
    session = _run(output, options.session)
    from_id = _run(output, lambda: session.resolve(refs[0])).id
    to_id = _run(output, lambda: session.resolve(refs[1])).id
    port_json = _run(output, lambda: session.get(from_id))
    found: list[str] = []
    for entry in cast(list[dict[str, Any]], port_json.neighbourhood.get("connections", [])):
        record = _run(output, lambda e=entry: session.get(e["ref"]["id"], depth=0)).record
        if record.get("from") == from_id and record.get("to") == to_id:
            found.append(entry["ref"]["id"])
    if not found:
        _fail(api.UsageError(f"no connection from {refs[0]} to {refs[1]}"), output)
    for connection in found:
        _wrote(options, output, lambda s, c=connection: s.remove(c, _actor()))


@main.group()
def invariant() -> None:
    """Invariants: add and remove."""


@invariant.command("add")
@click.argument("kind")
@click.option("--shape", required=True, type=click.Choice(["no_path", "no_cycle"]))
@click.option("--from", "from_refs", multiple=True, metavar="REF", help="Repeatable.")
@click.option("--to", "to_refs", multiple=True, metavar="REF", help="Repeatable.")
@click.option("--within", multiple=True, metavar="REF", help="Repeatable.")
@click.option("--unless-through", multiple=True, metavar="REF", help="Repeatable.")
@click.option("--satisfies", multiple=True, metavar="REQ", help="A requirement (repeatable).")
@_context_option
@_fields_option
@_format_option
@click.pass_obj
def invariant_add(
    options: _Options,
    kind: str,
    shape: str,
    from_refs: tuple[str, ...],
    to_refs: tuple[str, ...],
    within: tuple[str, ...],
    unless_through: tuple[str, ...],
    satisfies: tuple[str, ...],
    context: str,
    fields_json: str | None,
    output: str,
) -> None:
    """Create an invariant over paths of the connection kind KIND."""
    fields = _fields(
        fields_json,
        kind=kind,
        shape=shape,
        within=within,
        unless_through=unless_through,
        satisfies=satisfies,
    )
    if from_refs:
        fields["from"] = list(from_refs)
    if to_refs:
        fields["to"] = list(to_refs)
    _wrote(options, output, lambda s: s.create("invariant", fields, context, _actor()))


@invariant.command("remove")
@click.argument("ref")
@_format_option
@click.pass_obj
def invariant_remove(options: _Options, ref: str, output: str) -> None:
    """Remove the invariant REF."""
    _wrote(options, output, lambda s: s.remove(ref, _actor()))


@main.group()
def template() -> None:
    """Templates: write instances of them."""


@template.command("use")
@click.argument("template_ref", metavar="TEMPLATE")
@click.argument("name")
@click.option("--parent", "parents", multiple=True, metavar="REF", help="A parent (repeatable).")
@click.option(
    "--as",
    "assign",
    multiple=True,
    metavar="PART=REF",
    help="An existing record as the image of a part of the template (repeatable).",
)
@click.option("--copy", is_flag=True, help="Write a starting point that keeps no link.")
@_context_option
@_format_option
@click.pass_obj
def template_use(
    options: _Options,
    template_ref: str,
    name: str,
    parents: tuple[str, ...],
    assign: tuple[str, ...],
    copy: bool,
    context: str,
    output: str,
) -> None:
    """Write an instance of TEMPLATE (a template root), its root called NAME."""
    pairs: dict[str, str] = {}
    for item in assign:
        part, separator, ref = item.partition("=")
        if not separator or not part or not ref:
            raise click.BadParameter(f"{item!r} isn't PART=REF", param_hint="--as")
        pairs[part] = ref
    _wrote(
        options,
        output,
        lambda s: s.use_template(template_ref, name, parents, pairs, copy, context, _actor()),
    )


# ---- views (cli.md §5.8)

MODES = click.Choice(["centered", "focused"])


@main.group()
def view() -> None:
    """Views: add, edit, remove, show, enter, place and lay out."""


@view.command("add")
@click.argument("name")
@click.option("--of", "of_ref", metavar="REF", help="The element the view is of.")
@click.option("--depth", type=click.IntRange(min=0), help="Levels below it drawn.")
@click.option("--primary", is_flag=True, help="The view entering the element opens.")
@click.option("--element", "elements", multiple=True, metavar="REF", help="Repeatable.")
@_fields_option
@_format_option
@click.pass_obj
def view_add(
    options: _Options,
    name: str,
    of_ref: str | None,
    depth: int | None,
    primary: bool,
    elements: tuple[str, ...],
    fields_json: str | None,
    output: str,
) -> None:
    """Create a view called NAME."""
    fields = _fields(
        fields_json, name=name, of=of_ref, depth=depth, primary=primary or None, elements=elements
    )
    _wrote(options, output, lambda s: s.create("view", fields, actor=_actor()))


@view.command("edit")
@click.argument("ref")
@click.option("--name")
@click.option("--depth", type=click.IntRange(min=0))
@click.option("--element", "elements", multiple=True, metavar="REF", help="Repeatable.")
@click.option("--expanded", multiple=True, metavar="REF", help="Repeatable.")
@click.option("--hidden", multiple=True, metavar="REF", help="Repeatable.")
@click.option("--instance", "instances", multiple=True, metavar="REF", help="Repeatable.")
@_unset_option
@_fields_option
@_format_option
@click.pass_obj
def view_edit(
    options: _Options,
    ref: str,
    name: str | None,
    depth: int | None,
    elements: tuple[str, ...],
    expanded: tuple[str, ...],
    hidden: tuple[str, ...],
    instances: tuple[str, ...],
    unset: tuple[str, ...],
    fields_json: str | None,
    output: str,
) -> None:
    """Change the fields of the view REF; a repeated option replaces that field's list."""
    fields = _fields(
        fields_json,
        name=name,
        depth=depth,
        elements=elements,
        expanded=expanded,
        hidden=hidden,
        instances=instances,
    )
    _wrote(options, output, lambda s: s.update(ref, fields, unset, _actor()))


@view.command("remove")
@click.argument("ref")
@_format_option
@click.pass_obj
def view_remove(options: _Options, ref: str, output: str) -> None:
    """Remove the view REF."""
    _wrote(options, output, lambda s: s.remove(ref, _actor()))


@view.command("show")
@click.argument("ref")
@click.option(
    "--mode", type=MODES, help="Centered or focused (default: centered if it is of an element)."
)
@click.option("--reveal", multiple=True, metavar="REF", help="Expand to show it (repeatable).")
@click.pass_obj
def view_show(options: _Options, ref: str, mode: str | None, reveal: tuple[str, ...]) -> None:
    """Print the scene of the view REF, as JSON (api.md §4.15)."""
    session = _run("json", options.session)
    result = _run("json", lambda: session.scene(ref, cast(Any, mode), reveal))
    _json(result)


@view.command("enter")
@click.argument("ref", required=False)
@_format_option
@click.pass_obj
def view_enter(options: _Options, ref: str | None, output: str) -> None:
    """The primary view of the element REF (the root view without one), created if needed."""
    session = _run(output, options.session)
    result = _run(output, lambda: session.enter(ref, _actor()))
    if output == "json":
        _json(result)
        return
    _echo(result.summary())


@view.command("place")
@click.argument("view_ref", metavar="VIEW")
@click.argument("element_ref", metavar="ELEMENT")
@click.argument("x", type=int)
@click.argument("y", type=int)
@click.option("--mode", type=MODES)
@_format_option
@click.pass_obj
def view_place(
    options: _Options,
    view_ref: str,
    element_ref: str,
    x: int,
    y: int,
    mode: str | None,
    output: str,
) -> None:
    """Move ELEMENT's box in VIEW to X Y, in the scene's grid units."""
    _wrote(
        options,
        output,
        lambda s: s.place(view_ref, {element_ref: (x, y)}, cast(Any, mode), _actor()),
    )


@view.command("layout")
@click.argument("ref")
@click.option(
    "--element", "elements", multiple=True, metavar="REF", help="Only these (repeatable)."
)
@_format_option
@click.pass_obj
def view_layout(options: _Options, ref: str, elements: tuple[str, ...], output: str) -> None:
    """Lay the view REF out again, or only the elements given."""
    _wrote(options, output, lambda s: s.layout(ref, list(elements) or None, _actor()))


# ---- serving (ADR 0023)


@main.command()
@click.option("--port", default=8080, show_default=True, type=click.IntRange(1, 65535))
@click.option("--open", "open_browser", is_flag=True, help="Open the web app in a browser.")
@click.pass_obj
def serve(options: _Options, port: int, open_browser: bool) -> None:
    """Serve the web app and the API on localhost:PORT, for this machine only, until
    interrupted."""
    from pernocta import server

    session = _run("text", options.session)

    def started(url: str) -> None:
        click.echo(f"serving {session.dir} at {url} (Ctrl-C stops)", err=True)

    try:
        server.serve(session, _actor(), port, open_browser, started)
    except OSError as error:
        reason = os.strerror(error.errno) if error.errno else str(error)
        click.echo(
            f"pernocta: can't listen on 127.0.0.1:{port}: {reason}; choose another with --port",
            err=True,
        )
        sys.exit(2)
