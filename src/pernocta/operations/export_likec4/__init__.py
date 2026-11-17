"""`pernocta export likec4` (cli.md §5.11, ADR 0027): the model as a LikeC4 workspace,
written to a directory, and with `--serve`, LikeC4's own server on it, exporting again
whenever the model changes."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas
from pernocta.api.errors import UsageError
from pernocta.api.results import Json, Result

if TYPE_CHECKING:
    from pernocta.operations.export_likec4.work import ExportResult

FORMAT = "likec4"


@dataclass(frozen=True)
class WrittenResult(Result):
    """What the export wrote: the files that changed, under `out`."""

    out: Path
    written: tuple[str, ...]
    served: bool = False  # with `--serve`: what it wrote was said as it went
    code: int = 0  # the server's exit code, after `--serve`

    def body(self) -> Json:
        return {"format": FORMAT, "out": str(self.out), "written": list(self.written)}

    def summary(self) -> str:
        return f"{FORMAT}: {self.out}"


def _shown(path: Path, here: Path) -> str:
    try:
        return os.path.relpath(path, here)
    except ValueError:
        return str(path)


def _write(result: ExportResult) -> tuple[str, ...]:
    """Write the files whose content changed; returns their paths, relative to `out`."""
    written: list[str] = []
    for name, content in sorted(result.files.items()):
        path = result.out / name
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        written.append(name)
    return tuple(written)


def _run(invocation: operations.Invocation, a: operations.Json) -> Result:
    session = invocation.session()
    view: str | None = a.get("view")
    out = Path(a["out"]) if a.get("out") else None
    from pernocta.operations.export_likec4 import work

    first = work.export(session, view, out)
    written = _write(first)
    if not a["serve"]:
        return WrittenResult(first.out, written)
    from pernocta.operations.export_likec4 import serve as serving

    here = invocation.directory.resolve()
    for name in written:
        invocation.say(f"wrote {_shown(first.out / name, here)}")
    invocation.say(f"{FORMAT}: {_shown(first.out, here)}")

    def again(result: ExportResult) -> None:
        for name in _write(result):
            invocation.say(f"wrote {_shown(result.out / name, here)}")

    try:
        code = serving.serve(session, first, view, a.get("port"), again, invocation.say)
    except serving.NoLikeC4 as error:
        raise UsageError(str(error)) from error
    return WrittenResult(first.out, (), served=True, code=code)


def _lines(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    exported = cast(WrittenResult, result)
    return [f"wrote {_shown(exported.out / name, here)}" for name in exported.written]


def _notes(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    exported = cast(WrittenResult, result)
    return [] if exported.served else [f"{FORMAT}: {_shown(exported.out, here)}"]


OPERATIONS = (
    operations.Operation(
        name="export_likec4",
        params=(
            operations.Param(
                "view",
                {**schemas.STRING, "description": "Only this view."},
                operations.text,
                metavar="NAME",
            ),
            operations.Param(
                "out",
                {
                    **schemas.STRING,
                    "description": "The directory to write to.  [default: pernocta/.cache/likec4]",
                },
                operations.text,
                metavar="DIRECTORY",
            ),
            operations.Param(
                "serve",
                {
                    **schemas.BOOLEAN,
                    "default": False,
                    "description": "Then run LikeC4's server on it, exporting again whenever "
                    "the model changes, until Ctrl-C.",
                },
                operations.flag,
            ),
            operations.Param(
                "port",
                {
                    **schemas.INTEGER,
                    "minimum": 1,
                    "maximum": 65535,
                    "description": "The server's port.  [default: 5173]",
                },
                operations.count(1, 65535),
            ),
        ),
        result="WrittenResult",
        schemas={
            "WrittenResult": schemas.result(
                "WrittenResult", format=schemas.STRING, out=schemas.STRING, written=schemas.STRINGS
            )
        },
        run=_run,
        lines=_lines,
        notes=_notes,
        writes=True,
        terminal=operations.Terminal(
            ("export", "likec4"),
            "Export the model as a LikeC4 workspace another tool draws (ADR 0027).",
            lambda result, arguments: cast(WrittenResult, result).code,
            group="Export the model as diagrams another tool draws (ADR 0027).",
        ),
    ),
)
