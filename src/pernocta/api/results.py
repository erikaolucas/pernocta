"""The API's results (api.md §4): immutable, each with one JSON form and a short summary."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pernocta.api.version import API_VERSION
from pernocta.check.stats import Stats
from pernocta.problems import Finding, Location, Problem
from pernocta.registry.lock import Locked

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


def stats_json(stats: Stats) -> Json:
    return {
        "records": dict(stats.records),
        "total": stats.total,
        "elements": stats.elements,
        "bound": stats.bound,
        "planned": stats.planned,
        "external": stats.external,
        "unmapped": stats.unmapped,
        "bound_lines": stats.bound_lines,
        "per_thousand_lines": stats.per_thousand,
    }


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
    stats: Stats | None = None  # the whole project's, when asked for (ADR 0031 §2)

    def body(self) -> Json:
        found: Json = {
            "findings": [finding_json(f) for f in self.findings],
            "counts": counts(self.findings),
        }
        if self.stats is not None:
            found["stats"] = stats_json(self.stats)
        return found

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
class ContextResult(Result):
    """What an agent needs before a change (api.md §4.16): for each element, its record,
    requirements as links, invariants in words, findings, ports, neighbours, code,
    templates and children, within `limit` characters of JSON, and what was left out."""

    ref: Ref
    limit: int
    size: int
    requirement: Json | None  # for a requirement: it, its parent and children, as links
    elements: tuple[Json, ...]
    omitted: tuple[Json, ...]

    def body(self) -> Json:
        return {
            "ref": self.ref.object(),
            "limit": self.limit,
            "size": self.size,
            "requirement": self.requirement,
            "elements": list(self.elements),
            "omitted": list(self.omitted),
        }

    def summary(self) -> str:
        cut = f", {len(self.omitted)} parts omitted" if self.omitted else ""
        count = len(self.elements)
        return f"context for {self.ref.summary()}: {count} element{'s' * (count != 1)}{cut}"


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
class ExportResult(Result):
    """An export's files (ADR 0027), to be written under `out`; nothing is written yet."""

    format: str
    out: Path
    files: dict[str, str]  # path relative to `out` → text

    def body(self) -> Json:
        return {"format": self.format, "out": str(self.out), "files": dict(self.files)}

    def summary(self) -> str:
        return f"{self.format}: " + ", ".join(str(self.out / f) for f in sorted(self.files))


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
