"""Packs (api.md §4.6, §4.11): locking the project's packs, their status, and fetching the
grammars they read."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pernocta.api.errors import FetchFailed, ProjectLoadError, UsageError
from pernocta.code import grammars
from pernocta.operations.packs.results import FetchResult, LockResult, PacksResult, PackStatus
from pernocta.project import lock_packs
from pernocta.registry.directory import scan
from pernocta.registry.lock import read_lock
from pernocta.registry.selection import select
from pernocta.store import LoadError
from pernocta.store.config import load_config

if TYPE_CHECKING:
    from pernocta.api.session import Actor, Session


def lock(session: Session, actor: Actor | None = None) -> LockResult:
    del actor  # for the change journal (api.md §7)
    try:
        result = lock_packs(session.dir, session.packs_dir)
    except LoadError as error:
        raise ProjectLoadError(error.problems) from error
    return LockResult(result.changed, result.locked, result.findings)


def packs(session: Session) -> PacksResult:
    try:
        config = load_config(session.dir)
        lock = read_lock(session.dir)
    except LoadError as error:
        raise ProjectLoadError(error.problems) from error
    index = scan(session.packs_dir)
    selection = select(config.packs, index, lock)
    locked = {} if lock is None else {e.id: e.version for e in lock[0]}
    stale = any(f.code in ("K9", "K10") for f in selection.findings)
    ids = sorted(set(config.packs) | set(selection.chosen) | set(locked))
    statuses: list[PackStatus] = []
    for pack_id in ids:
        chosen = selection.chosen.get(pack_id)
        statuses.append(
            PackStatus(
                id=pack_id,
                range=config.packs.get(pack_id),
                locked=locked.get(pack_id),
                installed=tuple(str(i.version) for i in index.packs.get(pack_id, ())),
                current=not stale
                and chosen is not None
                and locked.get(pack_id) == str(chosen.version),
            )
        )
    return PacksResult(tuple(statuses))


def fetch(session: Session) -> FetchResult:
    """Download the grammars the project's packs read: the one operation that uses the
    network (ADR 0020 §1)."""
    project = session.load()
    wanted = sorted(
        {d.grammar for p in project.packs for d in p.domains.values() if d.grammar is not None}
    )
    source = grammars.current()
    if not isinstance(source, grammars.LanguagePack):
        raise UsageError("this session's grammars are given, not fetched")
    label = f"tree-sitter-language-pack {grammars.PACKAGE_VERSION}"
    try:
        fetched, present = source.fetch(wanted)
    except grammars.GrammarUnavailable as error:
        raise UsageError(str(error)) from error
    except Exception as error:  # the package's download errors
        raise FetchFailed(
            f"grammars couldn't be fetched ({label}): {type(error).__name__}: {error}"
        ) from error
    session.refresh()  # what was unknown for want of a grammar may be known now
    return FetchResult(tuple(fetched), tuple(present), label)
