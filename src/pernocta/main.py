"""pernocta's entry point (ADR 0034 §4): the one place above the interface layer, and so the
one that knows both interfaces. `pernocta mcp`, with no command after it, serves the
project over MCP; everything else is the command line, whose commands include those that
operations register under `mcp` (`pernocta mcp register`). The server is imported only
when it is started.
"""

from __future__ import annotations

import sys

import click

from pernocta import api
from pernocta.cli import main as command_line


@click.pass_context
def _serve(context: click.Context) -> None:
    """Serve the project to an agent over MCP, on stdin and stdout, until it disconnects.
    With a command, manage the server's registration instead."""
    if context.invoked_subcommand is not None:
        return
    options = context.obj
    try:
        session = api.open_project(options.directory, options.packs_dir)
    except api.PernoctaError as error:
        click.echo(f"pernocta: {error.message}", err=True)
        sys.exit(2)
    from pernocta.mcpserver import serve

    serve(session, options.here)


def _serving(group: click.Group) -> None:
    found = group.commands.get("mcp")
    if found is not None and not isinstance(found, click.Group):
        raise RuntimeError("`pernocta mcp` is a command, not a group of them")
    mcp = found or click.Group("mcp")
    mcp.invoke_without_command = True
    mcp.no_args_is_help = False  # decided when a group is made, from the line above
    mcp.callback = _serve
    mcp.help = _serve.__doc__
    if found is None:
        group.add_command(mcp)


_serving(command_line)
main = command_line
