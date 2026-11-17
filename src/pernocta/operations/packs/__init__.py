"""The packs a project uses (cli.md §5.5, api.md §4.6, §4.11, §4.12): `pernocta pack lock`,
`install`, `fetch` and `list`. Only the command line presents them: installing and fetching
are a person's steps, and locking follows from them."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas

if TYPE_CHECKING:
    from pernocta.api.results import Result
    from pernocta.operations.packs.results import (
        FetchResult,
        InstallResult,
        LockResult,
        PacksResult,
    )

type _Lines = operations.FindingLine


def _lock(invocation: operations.Invocation, _: operations.Json) -> Result:
    from pernocta.operations.packs import work

    return work.lock(invocation.session(), invocation.actor)


def _lock_lines(result: Result, finding: _Lines, pernocta_dir: Path, here: Path) -> list[str]:
    locked = cast("LockResult", result)
    return [f"{e.id} {e.version}" for e in locked.locked] + [finding(f) for f in locked.findings]


def _lock_notes(result: Result, _: _Lines, pernocta_dir: Path, here: Path) -> list[str]:
    return ["packs.lock written" if cast("LockResult", result).changed else "packs.lock unchanged"]


def _install(invocation: operations.Invocation, a: operations.Json) -> Result:
    from pernocta.operations.packs.install import install_pack

    return install_pack(Path(a["source"]), invocation.packs_dir, a["force"])


def _install_notes(result: Result, _: _Lines, pernocta_dir: Path, here: Path) -> list[str]:
    installed = cast("InstallResult", result)
    if installed.already:
        return []
    trust = ["the pack has code: installing it means trusting it (pack-api.md §2)"]
    has_code = (installed.path / "code").is_dir()
    return [*(trust if has_code else []), "projects use it after `pernocta pack lock`"]


def _fetch(invocation: operations.Invocation, _: operations.Json) -> Result:
    from pernocta.operations.packs import work

    return work.fetch(invocation.session())


def _fetch_lines(result: Result, _: _Lines, pernocta_dir: Path, here: Path) -> list[str]:
    fetched = cast("FetchResult", result)
    return [f"fetched {n}" for n in fetched.fetched] + [
        f"already fetched {n}" for n in fetched.present
    ]


def _fetch_notes(result: Result, _: _Lines, pernocta_dir: Path, here: Path) -> list[str]:
    fetched = cast("FetchResult", result)
    return [fetched.source if fetched.fetched or fetched.present else fetched.summary()]


def _list(invocation: operations.Invocation, _: operations.Json) -> Result:
    from pernocta.operations.packs import work

    return work.packs(invocation.session())


def _list_lines(result: Result, _: _Lines, pernocta_dir: Path, here: Path) -> list[str]:
    lines: list[str] = []
    for status in cast("PacksResult", result).packs:
        installed = ", ".join(status.installed) or "none"
        state = "current" if status.current else "not current"
        lines.append(
            f"{status.id}  range {status.range or '(required by a pack)'}  "
            f"locked {status.locked or 'no'}  installed {installed}  {state}"
        )
    return lines or ["no packs"]


_STRING_OR_NULL = schemas.nullable(schemas.STRING)

OPERATIONS = (
    operations.Operation(
        name="pack_lock",
        params=(),
        result="LockResult",
        schemas={
            "LockResult": schemas.result(
                "LockResult",
                changed=schemas.BOOLEAN,
                locked=schemas.array(
                    schemas.obj(
                        "Locked", id=schemas.STRING, version=schemas.STRING, hash=schemas.STRING
                    )
                ),
                findings=schemas.array(schemas.ref("Finding")),
            )
        },
        run=_lock,
        lines=_lock_lines,
        notes=_lock_notes,
        writes=True,
        terminal=operations.Terminal(
            ("pack", "lock"),
            "Pin the packs to the newest installed versions that fit, in packs.lock.",
            lambda result, arguments: 1 if cast("LockResult", result).failed else 0,
            group="The packs a project uses.",
        ),
    ),
    operations.Operation(
        name="pack_install",
        params=(
            operations.Param(
                "source",
                {**schemas.STRING, "description": "The directory holding the pack's pack.toml."},
                operations.text,
                required=True,
                positional=True,
                metavar="SOURCE",
            ),
            operations.Param(
                "force",
                {
                    **schemas.BOOLEAN,
                    "default": False,
                    "description": "Replace a different pack installed as this version.",
                },
                operations.flag,
            ),
        ),
        result="InstallResult",
        schemas={
            "InstallResult": schemas.result(
                "InstallResult",
                id=schemas.STRING,
                version=schemas.STRING,
                path=schemas.STRING,
                replaced=schemas.BOOLEAN,
                already=schemas.BOOLEAN,
                hash=schemas.STRING,
            )
        },
        run=_install,
        lines=lambda result, finding, pernocta_dir, here: [result.summary()],
        notes=_install_notes,
        writes=True,
        terminal=operations.Terminal(
            ("pack", "install"),
            "Install the pack in SOURCE (the directory holding its pack.toml) for every project.",
        ),
    ),
    operations.Operation(
        name="pack_fetch",
        params=(),
        result="FetchResult",
        schemas={
            "FetchResult": schemas.result(
                "FetchResult",
                fetched=schemas.STRINGS,
                present=schemas.STRINGS,
                source=schemas.STRING,
            )
        },
        run=_fetch,
        lines=_fetch_lines,
        notes=_fetch_notes,
        terminal=operations.Terminal(
            ("pack", "fetch"),
            "Download the grammars the project's packs read. Only this command uses the network.",
        ),
    ),
    operations.Operation(
        name="pack_list",
        params=(),
        result="PacksResult",
        schemas={
            "PacksResult": schemas.result(
                "PacksResult",
                packs=schemas.array(
                    schemas.obj(
                        "PackStatus",
                        id=schemas.STRING,
                        range=_STRING_OR_NULL,
                        locked=_STRING_OR_NULL,
                        installed=schemas.STRINGS,
                        current=schemas.BOOLEAN,
                    )
                ),
            )
        },
        run=_list,
        lines=_list_lines,
        terminal=operations.Terminal(
            ("pack", "list"), "The packs the project lists or needs, and their versions."
        ),
    ),
)
