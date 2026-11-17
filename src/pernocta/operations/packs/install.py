"""Installing a pack into the packs directory (api.md §4.12): the one write outside a
project, like `init`. Nothing is installed that a project couldn't load."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from pernocta.api.errors import AlreadyExists, InvalidChange, UsageError
from pernocta.operations.packs.results import InstallResult
from pernocta.problems import LoadError, Problem, Severity
from pernocta.registry.code import load_code
from pernocta.registry.directory import default_packs_dir
from pernocta.registry.lock import tree_hash
from pernocta.store.manifest import MANIFEST
from pernocta.store.packs import load_pack

_SKIPPED = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")


def install_pack(source: Path, packs_dir: Path | None = None, force: bool = False) -> InstallResult:
    if not (source / MANIFEST).is_file():
        raise UsageError(f"{source} isn't a pack: it has no {MANIFEST}")
    try:
        loaded = load_pack(source)
    except LoadError as error:
        raise InvalidChange(f"the pack in {source} can't be loaded", error.problems) from error
    pack = loaded.pack
    code = load_code(pack)
    unusable = [f for f in code.findings if f.code == "K12" and f.severity is Severity.ERROR]
    if unusable:
        raise InvalidChange(
            f"the code of the pack in {source} can't be used",
            [Problem(f.location, f.message) for f in unusable],
        )
    manifest = pack.manifest
    root = packs_dir or default_packs_dir()
    target = root / manifest.id / manifest.version
    digest = tree_hash(source)
    replaced = False
    if target.exists():
        if tree_hash(target) == digest:
            return InstallResult(manifest.id, manifest.version, target, False, True, digest)
        if not force:
            raise AlreadyExists(target)
        replaced = True
    target.parent.mkdir(parents=True, exist_ok=True)
    # Copied beside the target, then renamed in: a pack is never half installed.
    staging = Path(tempfile.mkdtemp(prefix=f".{manifest.version}.", dir=target.parent))
    try:
        shutil.copytree(source, staging / "pack", ignore=_SKIPPED)
        if replaced:
            old = staging / "old"
            target.rename(old)
        (staging / "pack").rename(target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return InstallResult(manifest.id, manifest.version, target, replaced, False, digest)
