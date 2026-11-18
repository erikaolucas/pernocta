"""The code index: what the project's binding schemes find in its files (ADR 0020 §3), and
the imports their edge schemes find (ADR 0030 §2).

Built from the files on each load, and never stored: model files hold only binding strings.
The working store (ADR 0001) will cache it, keyed by each file's content.

| Code | Finding |
|---|---|
| K16 | A `[pack.<id>]` table its pack refuses, including an `include` that isn't a list |
|     | of globs (error) |
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, cast

from pernocta import files
from pernocta.code import grammars
from pernocta.code.bindings import Definition, DefinitionIndex, Partial, Resolution, SourceFile
from pernocta.code.edges import Import
from pernocta.model.names import owner_of
from pernocta.problems import Finding, Location, Severity
from pernocta.registry.code import GuardedBinding, GuardedEdges
from pernocta.sets.domain import DomainFailure
from pernocta.sets.logic import Answer
from pernocta.store.packs import Pack

# ---- globs (record-format §2.5)


def glob_problem(glob: str) -> str | None:
    segments = glob.split("/")
    if not glob or glob.startswith("/") or any(s in ("", ".", "..") for s in segments):
        return f"globs are relative, with no empty, '.' or '..' segments: {glob!r}"
    return None


def glob_regex(glob: str) -> re.Pattern[str]:
    """`*` within a segment, `**` any number of whole segments, `?` one character."""
    segments = glob.split("/")
    parts: list[str] = []
    for i, segment in enumerate(segments):
        last = i == len(segments) - 1
        if segment == "**":
            parts.append(".+" if last else "(?:[^/]+/)*")
            continue
        converted = "".join(
            "[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c) for c in segment
        )
        parts.append(converted if last else converted + "/")
    return re.compile("".join(parts))


def specificity(glob: str) -> tuple[int, int]:
    """ADR 0004 rule 3: a longer literal prefix first, then fewer wildcards. Larger is more
    specific."""
    prefix = len(re.split(r"[*?]", glob, maxsplit=1)[0])
    wildcards = len(re.findall(r"\*\*|\*|\?", glob))
    return prefix, -wildcards


def matching_files(root: Path, glob: str) -> list[str]:
    """The files under `root` that `glob` matches, relative and with `/`, sorted, leaving
    out what git ignores and `.git` itself (record-format §2.5)."""
    pattern = glob_regex(glob)
    skipped = ignored(root)
    literal: list[str] = []
    for segment in glob.split("/")[:-1]:
        if any(c in segment for c in "*?"):
            break
        literal.append(segment)
    start = root.joinpath(*literal)
    found: list[str] = []
    walked = ["/".join(literal[: i + 1]) + "/" for i in range(len(literal))]
    if not files.is_dir(start) or ".git" in literal or any(d in skipped for d in walked):
        return found
    for directory, subdirectories, names in files.walk(start):
        here = Path(directory).relative_to(root).as_posix()
        prefix = "" if here == "." else here + "/"
        subdirectories[:] = [
            d for d in subdirectories if d != ".git" and f"{prefix}{d}/" not in skipped
        ]
        for name in names:
            relative = prefix + name
            if relative not in skipped and pattern.fullmatch(relative):
                found.append(relative)
    return sorted(found)


def ignored(root: Path) -> frozenset[str]:
    """What git ignores under `root` and doesn't track: files, and directories ending in
    `/`, relative to `root`. Nothing outside a git work tree, without git, or when `root`
    itself is ignored, since then git can't say what the project's own files are. Nothing
    in a commit, which holds only tracked files."""
    if files.committed(root):
        return frozenset()
    return files.value(f"ignored:{root}", partial(_git_ignored, root))


def _git_ignored(root: Path) -> frozenset[str]:
    command = ["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--directory"]
    try:
        listed = subprocess.run(
            [*command, "-z"], cwd=root, capture_output=True, check=False, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return frozenset()
    entries = frozenset(listed.stdout.decode("utf-8", "surrogateescape").split("\0")) - {""}
    if listed.returncode != 0 or "./" in entries:
        return frozenset()
    return entries


# ---- the index


@dataclass(frozen=True)
class ImportIndex:
    """Every import an edge scheme listed, by file, and the files whose imports are unknown."""

    imports: Mapping[str, tuple[Import, ...]]  # by file
    unknown: Mapping[str, str] = field(default_factory=dict[str, str])  # file → reason


@dataclass(frozen=True)
class CodeIndex:
    root: Path  # the project root
    schemes: Mapping[str, GuardedBinding] = field(default_factory=dict[str, GuardedBinding])
    indexes: Mapping[str, DefinitionIndex] = field(default_factory=dict[str, DefinitionIndex])
    files: Mapping[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])
    # Binding domains a pack declares that nothing can check, and why (D9).
    unusable: Mapping[str, str] = field(default_factory=dict[str, str])
    imports: Mapping[str, ImportIndex] = field(default_factory=dict[str, ImportIndex])

    def target(self, domain: str, found: Import) -> str | None:
        """What an import names in the project: the first of its targets the domain's
        binding scheme resolves, as a symbol; None for something outside the project."""
        named = self.named(domain, found)
        return None if named is None else named[0]

    def named(self, domain: str, found: Import) -> tuple[str, Definition] | None:
        """What an import names in the project: the first of its targets the domain's
        binding scheme resolves, with the first definition it resolves to; None for
        something outside the project."""
        for symbol in found.targets:
            resolution = self.resolve(f"{domain}:{symbol}")
            if (
                resolution is not None
                and resolution.answer is Answer.YES
                and resolution.definitions
            ):
                return symbol, resolution.definitions[0]
        return None

    def resolve(self, binding: str) -> Resolution | None:
        """What a symbol binding names; None when no scheme can tell (no implementation,
        or its grammar isn't fetched: K11 and K15 say so already)."""
        domain, _, symbol = binding.partition(":")
        scheme, index = self.schemes.get(domain), self.indexes.get(domain)
        if scheme is None or index is None:
            return None
        try:
            return scheme.resolve(symbol, index)
        except DomainFailure as failure:
            return Resolution(Answer.UNKNOWN, reason=str(failure))

    def contains(self, domain: str, outer: Definition, inner: Definition) -> Answer:
        if outer == inner:
            return Answer.YES
        try:
            return self.schemes[domain].contains(outer, inner)
        except DomainFailure:
            return Answer.UNKNOWN


def build_index(
    root: Path,
    pack_config: Mapping[str, Mapping[str, Any]],
    packs: Iterable[Pack],
    schemes: Mapping[str, GuardedBinding],
    edges: Mapping[str, GuardedEdges] | None = None,
) -> tuple[CodeIndex, list[Finding]]:
    """Read every file each scheme's pack includes, for its definitions and its imports."""
    findings: list[Finding] = []
    declared = {name: d for p in packs for name, d in p.domains.items()}
    available: frozenset[str] | None = None
    usable: dict[str, GuardedBinding] = {}
    indexes: dict[str, DefinitionIndex] = {}
    imports: dict[str, ImportIndex] = {}
    included: dict[str, tuple[str, ...]] = {}
    unusable: dict[str, str] = {}
    for name, domain in sorted(declared.items()):
        if "binding" in domain.capabilities and name not in schemes:
            unusable[name] = (
                f"pack {owner_of(name)} has no working binding implementation for it (K11, K12)"
            )
    for name, scheme in sorted(schemes.items()):
        wanted = declared[name].grammars if name in declared else frozenset[str]()
        if wanted:
            available = grammars.current().available() if available is None else available
            if missing := sorted(wanted - available):
                shown = ", ".join(repr(g) for g in missing)
                unusable[name] = f"its grammars {shown} can't be loaded (K15)"
                continue
        owner = owner_of(name)
        settings = pack_config.get(owner, {})
        where = Location(file=Path("pernocta.toml"), field=f"pack.{owner}")
        globs, problems = _include(settings)
        try:
            problems += scheme.settings_problems(settings)
        except DomainFailure as failure:
            problems.append(str(failure))
        for problem in problems:
            findings.append(Finding("K16", Severity.ERROR, f"`[pack.{owner}]`: {problem}", where))
        files = sorted({f for g in globs for f in matching_files(root, g)})
        usable[name] = scheme
        included[name] = tuple(files)
        edge_scheme = (edges or {}).get(name)
        indexes[name], found = _read(root, files, settings, scheme, edge_scheme)
        if found is not None:
            imports[name] = found
    return CodeIndex(root, usable, indexes, included, unusable, imports), findings


def _include(settings: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    raw: object = settings.get("include", [])
    if not isinstance(raw, list) or not all(isinstance(g, str) for g in cast(list[object], raw)):
        return [], ["`include` is a list of globs"]
    globs = cast(list[str], raw)
    problems = [p for g in globs if (p := glob_problem(g)) is not None]
    return [g for g in globs if glob_problem(g) is None], problems


def _read(
    root: Path,
    paths: list[str],
    settings: Mapping[str, Any],
    scheme: GuardedBinding,
    edges: GuardedEdges | None,
) -> tuple[DefinitionIndex, ImportIndex | None]:
    definitions: dict[str, tuple[Definition, ...]] = {}
    incomplete: dict[str, str] = {}
    imports: dict[str, tuple[Import, ...]] = {}
    unknown: dict[str, str] = {}
    for path in paths:
        try:
            source = files.read_bytes(root / path)
        except OSError as error:
            incomplete[path] = unknown[path] = str(error)
            continue
        file = SourceFile(path, source, settings)
        if edges is not None:
            # Like definitions, a file's imports depend on its content, settings and code.
            key = ("imports", id(edges.inner), id(grammars.current()), path, files.digest(source))
            key += (json.dumps(settings, sort_keys=True, default=str),)
            try:
                imports[path] = tuple(files.memo(key, partial(edges.imports, file)))
            except (LookupError, DomainFailure) as error:
                unknown[path] = str(error)
        try:
            # A file's definitions depend on its content, the settings, and the scheme's
            # code, which is loaded once per process (registry/code.py).
            key = (
                "definitions",
                id(scheme.inner),
                id(grammars.current()),
                path,
                files.digest(source),
                json.dumps(settings, sort_keys=True, default=str),
            )
            found = files.memo(key, partial(scheme.definitions, file))
        except (OSError, LookupError, DomainFailure) as error:
            incomplete[path] = str(error)
            continue
        if isinstance(found, Partial):
            incomplete[path] = found.reason
            found = found.definitions
        definitions[path] = tuple(sorted(found, key=lambda d: (d.range.start, d.symbol)))
    found_imports = None if edges is None else ImportIndex(imports, unknown)
    return DefinitionIndex(definitions, incomplete), found_imports
