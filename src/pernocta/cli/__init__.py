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
