"""The packs slice's results (api.md §4.6, §4.11, §4.12)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pernocta.api.results import Json, Result, finding_json
from pernocta.problems import Finding
from pernocta.registry.lock import Locked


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
