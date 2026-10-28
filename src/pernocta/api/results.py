"""The API's results (api.md §4): immutable, each with one JSON form and a short summary."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pernocta.api.version import API_VERSION
from pernocta.registry.lock import Locked
from pernocta.store.problems import Finding, Location, Problem

type Json = dict[str, Any]


def location_json(where: Location) -> Json:
    return {
        "file": None if where.file is None else where.file.as_posix(),
        "line": where.line,
        "record": where.record,
        "field": where.field,
    }


def finding_json(finding: Finding) -> Json:
    return {
        "code": finding.code,
        "severity": str(finding.severity),
        "message": finding.message,
        "location": location_json(finding.location),
    }


def counts(findings: tuple[Finding, ...]) -> dict[str, int]:
    tally = Counter(str(f.severity) for f in findings)
    return {severity: tally.get(severity, 0) for severity in ("error", "warning", "info")}


def counted(numbers: dict[str, int]) -> str:
    parts = [f"{numbers['error']} error{'s' * (numbers['error'] != 1)}"]
    parts.append(f"{numbers['warning']} warning{'s' * (numbers['warning'] != 1)}")
    parts.append(f"{numbers['info']} info")
    return ", ".join(parts)


class Result:
    """Every result: `to_json()` adds the API version to `body()`."""

    def body(self) -> Json:
        raise NotImplementedError

    def summary(self) -> str:
        raise NotImplementedError

    def to_json(self) -> Json:
        return {"api": API_VERSION, **self.body()}


@dataclass(frozen=True)
class Ref(Result):
    """A resolved reference (api.md §3)."""

    id: str
    record_type: str  # element, port, connection, invariant, view
    context: str  # "model", or a template context's owner
    path: str | None
    ref: str | None = None  # what was asked for, if this answers a `resolve`

    def object(self) -> Json:
        """The reference object results use to refer to a record."""
        return {
            "id": self.id,
            "record_type": self.record_type,
            "context": self.context,
            "path": self.path,
        }

    def body(self) -> Json:
        return {"ref": self.ref, **self.object()}

    def summary(self) -> str:
        where = "" if self.context in ("model", "registry") else f" in {self.context}'s templates"
        shown = f"{self.path} ({self.id})" if self.path else self.id
        return f"{self.record_type} {shown}{where}"


@dataclass(frozen=True)
class InitResult(Result):
    written: tuple[str, ...]  # relative to the directory given

    def body(self) -> Json:
        return {"written": list(self.written)}

    def summary(self) -> str:
        return "created a pernocta project: " + ", ".join(self.written)


@dataclass(frozen=True)
class CheckResult(Result):
    findings: tuple[Finding, ...]

    def body(self) -> Json:
        return {
            "findings": [finding_json(f) for f in self.findings],
            "counts": counts(self.findings),
        }

    def summary(self) -> str:
        if not self.findings:
            return "no findings"
        return counted(counts(self.findings))

    @property
    def failed(self) -> bool:
        return any(str(f.severity) == "error" for f in self.findings)


@dataclass(frozen=True)
class GetResult(Result):
    ref: Ref
    record: Json  # the record's table as its file holds it
    neighbourhood: Json
    findings: tuple[Finding, ...]

    def body(self) -> Json:
        return {
            "ref": self.ref.object(),
            "record": self.record,
            "neighbourhood": self.neighbourhood,
            "findings": [finding_json(f) for f in self.findings],
        }

    def summary(self) -> str:
        found = f"; {counted(counts(self.findings))}" if self.findings else ""
        return f"{self.ref.summary()}{found}"


@dataclass(frozen=True)
class ListResult(Result):
    items: tuple[Json, ...]
    next: str | None

    def body(self) -> Json:
        return {"items": list(self.items), "next": self.next}

    def summary(self) -> str:
        more = f", more from {self.next}" if self.next else ""
        return f"{len(self.items)} records{more}"


@dataclass(frozen=True)
class SceneResult(Result):
    """A view computed into positioned shapes (api.md §4.15, ADR 0021 §7)."""

    scene: Json

    def body(self) -> Json:
        return {"scene": self.scene}

    def summary(self) -> str:
        scene = self.scene
        problems = len(scene["problems"])
        return (
            f"view {scene['view']}, {scene['mode']}: {len(scene['boxes'])} boxes, "
            f"{len(scene['edges'])} edges" + (f", {problems} problems" if problems else "")
        )


@dataclass(frozen=True)
class EnterResult(Result):
    """The view entering an element opens (ADR 0021 §3)."""

    view: Ref
    created: bool
    write: WriteResult | None = None

    def body(self) -> Json:
        return {
            "view": self.view.object(),
            "created": self.created,
            "write": None if self.write is None else self.write.body(),
        }

    def summary(self) -> str:
        return f"{'created' if self.created else 'opened'} view {self.view.id}"


@dataclass(frozen=True)
class FollowResult(Result):
    """Where to go to see elements added elsewhere (ADR 0021 §6)."""

    view: Ref | None  # the view to switch to, if it exists
    enter: Ref | None  # else the element to enter, creating its primary view
    reveal: tuple[Ref, ...]
    highlight: tuple[Ref, ...]
    same: bool = False  # the current view draws them already

    def body(self) -> Json:
        return {
            "view": None if self.view is None else self.view.object(),
            "enter": None if self.enter is None else self.enter.object(),
            "reveal": [r.object() for r in self.reveal],
            "highlight": [r.object() for r in self.highlight],
            "same": self.same,
        }

    def summary(self) -> str:
        if self.same:
            return "the current view shows them"
        where = self.view.id if self.view else f"enter {self.enter.id}" if self.enter else "root"
        return f"follow to {where}, revealing {len(self.reveal)}"


@dataclass(frozen=True)
class RevisionResult(Result):
    """One revision of a session's view of the project (api.md §4.13): what changed since
    the revision before, or, if the project stopped loading, why."""

    number: int
    loadable: bool = True
    files: tuple[str, ...] = ()  # relative to `pernocta/` (`../src/…` for code), or absolute
    added: tuple[Ref, ...] = ()
    changed: tuple[Ref, ...] = ()
    removed: tuple[Ref, ...] = ()
    findings_added: tuple[Finding, ...] = ()
    findings_resolved: tuple[Finding, ...] = ()
    problems: tuple[Problem, ...] = ()

    def body(self) -> Json:
        return {
            "revision": self.number,
            "loadable": self.loadable,
            "files": list(self.files),
            "added": [r.object() for r in self.added],
            "changed": [r.object() for r in self.changed],
            "removed": [r.object() for r in self.removed],
            "findings_added": [finding_json(f) for f in self.findings_added],
            "findings_resolved": [finding_json(f) for f in self.findings_resolved],
            "problems": [
                {"location": location_json(p.location), "message": p.message} for p in self.problems
            ],
        }

    def summary(self) -> str:
        if not self.loadable:
            count = len(self.problems)
            return f"revision {self.number}: the project can't be loaded ({count} problems)"
        parts = [
            f"{len(refs)} {verb}"
            for verb, refs in (
                ("added", self.added),
                ("changed", self.changed),
                ("removed", self.removed),
            )
            if refs
        ]
        if self.findings_added or self.findings_resolved:
            parts.append(f"findings +{len(self.findings_added)} -{len(self.findings_resolved)}")
        return f"revision {self.number}: " + (
            ", ".join(parts) or f"{len(self.files)} files changed"
        )


@dataclass(frozen=True)
class ChangesResult(Result):
    """The revisions after one a client has seen (api.md §4.13)."""

    revisions: tuple[RevisionResult, ...]
    current: int
    reset: bool = False  # the revision asked about is too old: reload everything

    def body(self) -> Json:
        return {
            "current": self.current,
            "reset": self.reset,
            "revisions": [r.body() for r in self.revisions],
        }

    def summary(self) -> str:
        if self.reset:
            return f"at revision {self.current}: too far behind, reload everything"
        return f"at revision {self.current}: {len(self.revisions)} new"


@dataclass(frozen=True)
class WriteResult(Result):
    """What a write did (api.md §4.9)."""

    created: tuple[Ref, ...] = ()
    updated: tuple[Ref, ...] = ()
    removed: tuple[Ref, ...] = ()
    files: tuple[str, ...] = ()  # relative to the pernocta/ directory
    findings_added: tuple[Finding, ...] = ()
    findings_resolved: tuple[Finding, ...] = ()
    revision: int | None = None  # the session's revision once the write is seen (§4.13)

    def body(self) -> Json:
        return {
            "revision": self.revision,
            "created": [r.object() for r in self.created],
            "updated": [r.object() for r in self.updated],
            "removed": [r.object() for r in self.removed],
            "files": list(self.files),
            "findings_added": [finding_json(f) for f in self.findings_added],
            "findings_resolved": [finding_json(f) for f in self.findings_resolved],
        }

    def summary(self) -> str:
        lines: list[str] = []
        for verb, refs in (
            ("created", self.created),
            ("updated", self.updated),
            ("removed", self.removed),
        ):
            lines += [f"{verb} {ref.summary()}" for ref in refs]
        if not self.files:
            lines.append("no file changed")
        if self.findings_added:
            lines.append(f"findings added: {counted(counts(self.findings_added))}")
        if self.findings_resolved:
            lines.append(f"findings resolved: {counted(counts(self.findings_resolved))}")
        return "\n".join(lines)


@dataclass(frozen=True)
class NewRequirementResult(Result):
    id: str
    file: str  # relative to the pernocta/ directory

    def body(self) -> Json:
        return {"id": self.id, "file": self.file}

    def summary(self) -> str:
        return f"created requirement {self.id}: {self.file}"


@dataclass(frozen=True)
class FormatResult(Result):
    rewritten: tuple[str, ...]  # relative to the pernocta/ directory
    canonical: bool  # whether every file already was
    checked_only: bool = False

    def body(self) -> Json:
        return {"rewritten": list(self.rewritten), "canonical": self.canonical}

    def summary(self) -> str:
        if self.canonical:
            return "every file is canonical"
        verb = "would rewrite" if self.checked_only else "rewrote"
        return f"{verb} " + ", ".join(self.rewritten)


@dataclass(frozen=True)
class LockResult(Result):
    changed: bool
    locked: tuple[Locked, ...]
    findings: tuple[Finding, ...] = ()

    def body(self) -> Json:
        return {
            "changed": self.changed,
            "locked": [{"id": e.id, "version": e.version, "hash": e.hash} for e in self.locked],
            "findings": [finding_json(f) for f in self.findings],
        }

    def summary(self) -> str:
        pinned = ", ".join(f"{e.id} {e.version}" for e in self.locked) or "no packs"
        return f"{'locked' if self.changed else 'lock unchanged'}: {pinned}"

    @property
    def failed(self) -> bool:
        return any(str(f.severity) == "error" for f in self.findings)


@dataclass(frozen=True)
class PackStatus:
    id: str
    range: str | None  # None for a pack only another pack requires
    locked: str | None
    installed: tuple[str, ...]  # newest first
    current: bool

    def to_json(self) -> Json:
        return {
            "id": self.id,
            "range": self.range,
            "locked": self.locked,
            "installed": list(self.installed),
            "current": self.current,
        }


@dataclass(frozen=True)
class PacksResult(Result):
    packs: tuple[PackStatus, ...] = field(default_factory=tuple[PackStatus, ...])

    def body(self) -> Json:
        return {"packs": [p.to_json() for p in self.packs]}

    def summary(self) -> str:
        stale = [p.id for p in self.packs if not p.current]
        status = f"; not current: {', '.join(stale)}" if stale else ""
        return f"{len(self.packs)} packs{status}"


@dataclass(frozen=True)
class InstallResult(Result):
    """A pack installed into the packs directory (api.md §4.12)."""

    id: str
    version: str
    path: Path
    replaced: bool  # a different pack with the same version was there (`force`)
    already: bool  # the same pack was there already: nothing was written
    hash: str

    def body(self) -> Json:
        return {
            "id": self.id,
            "version": self.version,
            "path": str(self.path),
            "replaced": self.replaced,
            "already": self.already,
            "hash": self.hash,
        }

    def summary(self) -> str:
        state = (
            "already installed" if self.already else "replaced" if self.replaced else "installed"
        )
        return f"{state} {self.id} {self.version} in {self.path}"


@dataclass(frozen=True)
class FetchResult(Result):
    """Grammars the project's packs read (api.md §4.11)."""

    fetched: tuple[str, ...]  # downloaded by this call
    present: tuple[str, ...]  # fetched already
    source: str  # where grammars come from, with its version

    def body(self) -> Json:
        return {"fetched": list(self.fetched), "present": list(self.present), "source": self.source}

    def summary(self) -> str:
        if not self.fetched and not self.present:
            return "no pack reads a grammar"
        parts = [f"fetched {', '.join(self.fetched)}"] if self.fetched else []
        if self.present:
            parts.append(f"already fetched {', '.join(self.present)}")
        return "; ".join(parts)


@dataclass(frozen=True)
class ResourceResult(Result):
    uri: str
    mime_type: str
    text: str

    def body(self) -> Json:
        return {"uri": self.uri, "mime_type": self.mime_type, "text": self.text}

    def summary(self) -> str:
        return f"{self.uri} ({self.mime_type})"
