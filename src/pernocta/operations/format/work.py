"""Formatting (api.md §4.5, ADR 0010): every model and template file in its canonical form,
and the generated blocks of requirement files (record-format §7.2)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from pernocta.api.errors import ProjectLoadError, StaleWrite
from pernocta.api.results import Json, Result
from pernocta.requirements import links
from pernocta.store import LoadError, ModelStore

if TYPE_CHECKING:
    from pernocta.api.session import Actor, Session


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


def format(session: Session, check_only: bool = False, actor: Actor | None = None) -> FormatResult:
    del actor  # for the change journal (api.md §7)
    store = ModelStore(session.dir)
    before = _files(session.dir)
    try:
        loaded = store.load()
    except LoadError as error:
        raise ProjectLoadError(error.problems) from error
    rendered = store.render(loaded.model, loaded.config, loaded.templates)
    # Requirement files: only their generated blocks (record-format §7.2).
    rendered |= links.rendered(
        loaded.model, loaded.requirements, store.placement(loaded.model, loaded.config)
    )
    rewritten = sorted(
        path.as_posix()
        for path in set(before) | set(rendered)
        if before.get(path) != rendered.get(path)
    )
    if check_only or not rewritten:
        return FormatResult(tuple(rewritten), not rewritten, check_only)
    now = _files(session.dir)
    if now != before:
        raise StaleWrite(
            sorted(p.as_posix() for p in set(before) | set(now) if before.get(p) != now.get(p))
        )
    store.save(loaded.model, loaded.templates)
    return FormatResult(tuple(rewritten), False)


def _files(pernocta_dir: Path) -> dict[Path, str]:
    """The model, template and requirement files, by path relative to `pernocta/`."""
    found: dict[Path, str] = {}
    for directory, pattern in (
        ("model", "*.toml"),
        ("templates", "*.toml"),
        ("requirements", "*.md"),
    ):
        for path in sorted((pernocta_dir / directory).rglob(pattern)):
            found[path.relative_to(pernocta_dir)] = path.read_text(encoding="utf-8")
    return found
