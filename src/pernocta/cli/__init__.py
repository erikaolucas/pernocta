"""The `pernocta` command line (docs/spec/cli.md): a thin client of `pernocta.api`.

Every command is one API operation. The commands of registered operations (ADR 0034 §3,
`pernocta.api.operations`) are built from what they register: their arguments, options,
help and exit codes. The rest are written here until their operations move into slices.
With `--format json` it prints the operation's result as JSON; otherwise text for
people.

Exit codes: 0 fine, 1 errors among `check`'s findings (or a non-canonical file for
`format --check`), 2 a usage error or a project that can't be loaded.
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

from pernocta import api, text
from pernocta.api import Finding
from pernocta.api import operations as registration
from pernocta.api.results import Result
from pernocta.api.session import PERNOCTA_DIR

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


# ---- text


def _finding_line(finding: Finding, pernocta_dir: Path, here: Path) -> str:
    severity = click.style(str(finding.severity), fg=COLOURS.get(str(finding.severity)))
    return text.finding_line(finding, text.where(finding.location, pernocta_dir, here), severity)


def _echo(text: str = "") -> None:
    click.echo(text, color=_colour())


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


# ---- registered operations (ADR 0034 §3)


def present(group: click.Group, operations: Iterable[registration.Operation]) -> None:
    """Add a command to `group` for each operation the command line presents, in the groups
    its words name, creating those that don't exist."""
    for operation in operations:
        if operation.terminal is None:
            continue
        *words, name = operation.terminal.command
        parent = group
        for word in words:
            found = parent.commands.get(word)
            if found is None:
                found = click.Group(word)
                parent.add_command(found)
            if not isinstance(found, click.Group):
                raise RuntimeError(f"`{word}` is a command, not a group of them")
            if word == words[-1] and operation.terminal.group and not found.help:
                found.help = operation.terminal.group
            parent = found
        if name in parent.commands:
            words = " ".join(operation.terminal.command)
            raise RuntimeError(f"`pernocta {words}` is registered and written by hand")
        parent.add_command(_command(operation, name))


def _python(name: str) -> str:
    return name.replace("-", "_")


def _parameter(param: registration.Param) -> click.Parameter:
    schema = param.schema
    kind = schema.get("type")
    choices = schema.get("enum")
    value_type: click.ParamType[Any] | None = None
    if choices is not None:
        value_type = click.Choice([str(c) for c in choices])
    elif kind == "integer":
        value_type = click.IntRange(min=schema.get("minimum"), max=schema.get("maximum"))
    if param.positional:
        return click.Argument(
            [_python(param.name)],
            nargs=-1 if kind == "array" else 1,
            required=param.required,
            type=value_type,
            metavar=param.metavar,
        )
    if param.flags and choices is not None:
        raise RuntimeError("flags are made in `_parameters`")
    declaration = [f"--{param.option or param.name.replace('_', '-')}", _python(param.name)]
    if kind == "boolean":
        return click.Option(declaration, is_flag=True, default=bool(param.default), help=param.help)
    return click.Option(
        declaration,
        type=value_type,
        multiple=kind == "array",
        required=param.required,
        default=param.default,
        show_default=param.default is not None,
        metavar="JSON" if kind == "object" else param.metavar,
        help=param.help,
    )


def _parameters(param: registration.Param) -> list[click.Parameter]:
    """A parameter's arguments or options: an `enum` with `flags` is one flag per value."""
    choices = param.schema.get("enum")
    if not param.flags or choices is None:
        return [_parameter(param)]
    return [
        click.Option([f"--{value}", _python(param.name)], flag_value=value, help=f"{value}.")
        for value in choices
    ]


def _argument(param: registration.Param, value: object) -> object:
    """A value as Click gives it, as the operation takes it: a list for a repeated option, a
    JSON object parsed, and nothing for what wasn't given."""
    if isinstance(value, tuple):
        return list(cast(tuple[object, ...], value)) or None
    if param.schema.get("type") == "object" and isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError as error:
            raise click.BadParameter(str(error), param_hint=f"--{param.name}") from error
    return value


def _command(operation: registration.Operation, name: str) -> click.Command:
    terminal = operation.terminal
    assert terminal is not None

    def callback(output: str, **values: object) -> None:
        options = click.get_current_context().find_object(_Options)
        assert options is not None
        arguments = {p.name: _argument(p, values[_python(p.name)]) for p in operation.params}
        for p in operation.params:
            if p.flags and p.required and arguments[p.name] is None:
                choices = cast(list[str], p.schema["enum"])
                raise click.UsageError(f"give {' or '.join(f'--{c}' for c in choices)}")
        invocation = registration.Invocation(
            options.directory or Path.cwd(), _actor(), options.packs_dir, say=_echo
        )
        result = _run(output, lambda: operation.call(invocation, arguments))
        if output == "json":
            _json(result)
        else:
            opened = invocation.opened
            pernocta_dir = opened.dir if opened else invocation.directory / PERNOCTA_DIR

            def finding(f: Finding) -> str:
                return _finding_line(f, pernocta_dir, options.here)

            lines = operation.lines(result, finding, pernocta_dir, options.here)
            for number, line in enumerate(lines):
                _echo(click.style(line, bold=True) if number == 0 and terminal.headline else line)
            if operation.notes is not None:
                for line in operation.notes(result, finding, pernocta_dir, options.here):
                    click.echo(line, err=True, color=_colour())
        sys.exit(terminal.exit(result, operation.checked(arguments)))

    params = [c for p in operation.params for c in _parameters(p)]
    params.append(
        click.Option(["--format", "output"], type=FORMATS, default="text", show_default=True)
    )
    return click.Command(name, params=params, callback=callback, help=terminal.help)


present(main, registration.registered())
