"""A whole project: its model, its packs and its registry, with every finding.

    load_project(pernocta_dir) → the model, the chosen packs, the registry, findings
    lock_packs(pernocta_dir)   → resolve afresh and write `pernocta/packs.lock`

Packs are found in the user-global packs directory (ADR 0014 §6) unless `packs_dir` is
given, as tests and CI do.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any

from pernocta import files
from pernocta.check.bindings import binding_findings
from pernocta.check.invariants import invariant_findings
from pernocta.check.kinds import kind_findings
from pernocta.check.requirements import requirement_findings
from pernocta.check.templates import template_findings
from pernocta.code import grammars
from pernocta.code.index import CodeIndex, build_index
from pernocta.model.model import Model
from pernocta.registry import Registry, assemble
from pernocta.registry.code import GuardedBinding, load_code
from pernocta.registry.directory import Installed, PackIndex, default_packs_dir, scan
from pernocta.registry.lock import Locked, read_lock, tree_hash, write_lock
from pernocta.registry.resolve import project_requirements, resolve
from pernocta.registry.selection import select
from pernocta.sets.domain import Domain
from pernocta.store import LoadError, LoadResult, ModelStore
from pernocta.store.config import load_config
from pernocta.store.packs import Pack, load_pack
from pernocta.store.problems import Finding, Location, Severity, finding_order
from pernocta.store.store import Changes


@dataclass(frozen=True)
class ProjectResult:
    project: LoadResult
    packs: tuple[Pack, ...]
    registry: Registry
    findings: tuple[Finding, ...]
    code: CodeIndex | None = None  # what the packs' binding schemes find (ADR 0020)


def load_project(
    pernocta_dir: Path, packs_dir: Path | None = None, overrides: Changes | None = None
) -> ProjectResult:
    """Load a project with its packs. Raises LoadError if its own files can't be loaded.
    `overrides` load some files as they would be after a change (`ModelStore.load`)."""
    project = ModelStore(pernocta_dir).load(overrides)
    index = scan(packs_dir or files.value("packs_dir", default_packs_dir))
    grammar_state = files.value("grammars", _grammar_state)
    selection = select(project.config.packs, index, read_lock(pernocta_dir))
    findings = [*project.findings, *selection.findings]
    explained = set(selection.explained)
    packs: list[Pack] = []
    implementations: dict[str, Domain[Any]] = {}
    schemes: dict[str, GuardedBinding] = {}
    for pack_id, installed in selection.chosen.items():
        try:
            digest = tree_hash(installed.root)
            root = installed.root
            result = files.memo(("load_pack", root, digest), partial(load_pack, root))
        except LoadError as error:
            explained.add(pack_id)
            problems = "; ".join(str(problem) for problem in error.problems)
            findings.append(
                Finding(
                    "K7",
                    Severity.ERROR,
                    f"pack {pack_id} {installed.manifest.version} can't be loaded, so everything "
                    f"it provides is unknown: {problems}",
                    Location(file=installed.display),
                )
            )
            continue
        packs.append(result.pack)
        findings.extend(result.findings)
        pack = result.pack
        code = files.memo(("load_code", root, digest, grammar_state), partial(load_code, pack))
        implementations.update(code.implementations)
        schemes.update(code.bindings)
        findings.extend(code.findings)
    findings.extend(_directory_problems(index, project.config.packs, selection.chosen.values()))
    registry = assemble(project, packs, frozenset(explained), index.ids, implementations)
    findings.extend(registry.findings)
    findings.extend(kind_findings(project, registry.registry))
    findings.extend(template_findings(project, registry.registry))
    findings.extend(invariant_findings(project, registry.registry))
    findings.extend(requirement_findings(project))
    index, index_findings = build_index(
        project.config.root, project.config.pack_config, packs, schemes
    )
    findings.extend(index_findings)
    findings.extend(binding_findings(project, pernocta_dir, index))
    ordered = tuple(sorted(dict.fromkeys(findings), key=finding_order))
    model = replace(project.model, transient=transient_roots(project.model, registry.registry))
    project = replace(project, model=model)
    return ProjectResult(project, tuple(packs), registry.registry, ordered, index)


def transient_roots(model: Model, registry: Registry) -> frozenset[str]:
    """The instance roots that are transient (ADR 0025): those that say so, and those that
    don't say but whose template's root does."""
    found: set[str] = set()
    for element in model.elements.values():
        for entry in element.templates:
            if entry.root is not None:
                continue
            if element.transient is not None:
                if element.transient:
                    found.add(element.id)
                continue
            owner, _, key = entry.of.partition(":")
            context = registry.templates.get(owner)
            root = context.model.elements.get(key) if context is not None else None
            if root is not None and root.transient:
                found.add(element.id)
    return frozenset(found)


def _grammar_state() -> tuple[int, frozenset[str]]:
    """Which grammars can be loaded, and from where: K15 and the code index depend on it."""
    source = grammars.current()
    return id(source), source.available()


@dataclass(frozen=True)
class LockResult:
    changed: bool
    locked: tuple[Locked, ...]
    findings: tuple[Finding, ...]


def lock_packs(pernocta_dir: Path, packs_dir: Path | None = None) -> LockResult:
    """Resolve the newest installed versions that fit, and write them to `packs.lock`."""
    config = load_config(pernocta_dir)
    index = scan(packs_dir or default_packs_dir())
    resolution = resolve(project_requirements(config.packs), index)
    locked = tuple(
        Locked(pack_id, installed.manifest.version, tree_hash(installed.root))
        for pack_id, installed in resolution.chosen.items()
    )
    changed = write_lock(pernocta_dir, locked)
    findings = [
        *resolution.findings,
        *_directory_problems(index, config.packs, resolution.chosen.values()),
    ]
    return LockResult(changed, locked, tuple(sorted(findings, key=finding_order)))


def _directory_problems(
    index: PackIndex, listed: Iterable[str], chosen: Iterable[Installed]
) -> list[Finding]:
    """K7 for unusable pack directories, only for packs this project lists or needs."""
    relevant = set(listed)
    for installed in chosen:
        relevant.add(installed.id)
        relevant.update(installed.manifest.requires)
    return [finding for pack_id in sorted(relevant) for finding in index.problems.get(pack_id, ())]
