"""`pernocta mcp register` (cli.md §5.10, ADR 0028 §3, ADR 0034 §4): registering the MCP
server for agents working in a directory, and unregistering it, following P5.

It shows what it would write and writes nothing, unless `--yes`: a dry run is the default,
for people and agents alike. Written, it is verified by starting the registered command as
the agent host would. A directory with no project gets an empty one first.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pernocta.api import operations, schemas
from pernocta.api.results import Json, Result

if TYPE_CHECKING:
    from pernocta.operations.mcp_registration.registration import Change, Verification

PERNOCTA_DIR = "pernocta"
APPROVE = "Claude Code asks you to approve the server the next time it starts here."


@dataclass(frozen=True)
class RegistrationResult(Result):
    project: str | None  # the name of the project created, or to be created
    changes: tuple[Change, ...]
    notes: tuple[str, ...]
    applied: bool
    written: tuple[tuple[str, str], ...]  # (what was done, path)
    verification: Verification | None

    @property
    def pending(self) -> bool:
        """Whether there is anything to write."""
        return self.project is not None or any(c.action != "unchanged" for c in self.changes)

    def body(self) -> Json:
        return {
            "project": self.project,
            "changes": [
                {"path": c.path, "action": c.action, "reason": c.reason, "diff": c.diff()}
                for c in self.changes
            ],
            "notes": list(self.notes),
            "applied": self.applied,
            "written": [{"action": a, "path": p} for a, p in self.written],
            "verification": None
            if self.verification is None
            else {"ok": self.verification.ok, "message": self.verification.message},
        }

    def summary(self) -> str:
        return "registered" if self.applied else "nothing written"


def _run(invocation: operations.Invocation, arguments: operations.Json) -> Result:
    from pernocta.api.session import init
    from pernocta.operations.mcp_registration import registration

    target = invocation.directory
    remove: bool = arguments["remove"]
    name: str = arguments["name"]
    creating = not remove and not (target / PERNOCTA_DIR).exists()
    shown = registration.plan(target, remove=remove)
    project = name if creating else None
    result = RegistrationResult(project, shown.changes, shown.notes, False, (), None)
    if not result.pending:
        verified = None if remove else registration.verify(target)
        return RegistrationResult(None, shown.changes, shown.notes, False, (), verified)
    if not arguments["yes"]:
        return result
    written: list[tuple[str, str]] = []
    if creating:
        written += [("created", path) for path in init(target, name, invocation.actor).written]
    for path in registration.apply(shown):
        written.append(("wrote" if (target / path).exists() else "deleted", path))
    verified = None if remove else registration.verify(target)
    return RegistrationResult(project, shown.changes, shown.notes, True, tuple(written), verified)


def _lines(result: Result, _: operations.FindingLine, pernocta_dir: Path, here: Path) -> list[str]:
    shown = cast(RegistrationResult, result)
    lines: list[str] = []
    if shown.project is not None:
        lines.append(f"create {PERNOCTA_DIR}/: a new, empty project named {shown.project}")
    for change in shown.changes:
        lines.append(f"{change.action} {change.path}: {change.reason}")
        lines += ["  " + line for line in change.diff()]
    lines += [f"note: {note}" for note in shown.notes]
    if not shown.pending:
        lines.append("nothing to write")
    elif not shown.applied:
        lines.append("dry run: nothing written; --yes writes it")
    lines += [f"{action} {path}" for action, path in shown.written]
    if shown.verification is not None:
        if shown.verification.ok:
            lines += [f"verified: {shown.verification.message}", APPROVE]
        else:
            lines.append(f"not verified: {shown.verification.message}")
    return lines


def _exit(result: Result, arguments: operations.Json) -> int:
    verification = cast(RegistrationResult, result).verification
    return 1 if verification is not None and not verification.ok else 0


_CHANGE = schemas.obj(
    "RegistrationChange",
    path=schemas.STRING,
    action={"enum": ["create", "update", "delete", "unchanged"]},
    reason=schemas.STRING,
    diff=schemas.STRINGS,
)

OPERATIONS = (
    operations.Operation(
        name="mcp_register",
        params=(
            operations.Param(
                "remove",
                {**schemas.BOOLEAN, "default": False, "description": "Unregister it instead."},
                operations.flag,
            ),
            operations.Param(
                "yes",
                {
                    **schemas.BOOLEAN,
                    "default": False,
                    "description": "Write the changes; without it, they are only shown.",
                },
                operations.flag,
            ),
            operations.Param(
                "name",
                {
                    **schemas.STRING,
                    "default": "project",
                    "description": "The name of the project created, if there is none.",
                },
                operations.text,
            ),
        ),
        result="RegistrationResult",
        schemas={
            "RegistrationChange": _CHANGE,
            "RegistrationResult": schemas.result(
                "RegistrationResult",
                project=schemas.nullable(schemas.STRING),
                changes=schemas.array(schemas.ref("RegistrationChange")),
                notes=schemas.STRINGS,
                applied=schemas.BOOLEAN,
                written=schemas.array(
                    schemas.obj("Written", action=schemas.STRING, path=schemas.STRING)
                ),
                verification=schemas.nullable(
                    schemas.obj("Verification", ok=schemas.BOOLEAN, message=schemas.STRING)
                ),
            ),
        },
        run=_run,
        lines=_lines,
        writes=True,
        terminal=operations.Terminal(
            ("mcp", "register"),
            "Register the MCP server for agents working here: .mcp.json, and a section for "
            "agents in CLAUDE.md or AGENTS.md, creating the project if there is none. Shows "
            "what would change; --yes writes it, then starts the server to verify it.",
            _exit,
        ),
    ),
)
