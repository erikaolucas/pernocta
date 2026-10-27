"""`pernocta/packs.lock`: the pack versions a project is checked against (ADR 0014 §6).

The lock is committed, so the repository, not the machine, decides what the model means.
pernocta writes it, only when asked, in one canonical form:

    # pernocta pack lock. Written by pernocta; do not edit by hand (ADR 0014).
    format = 1

    [[pack]]
    id = "testkit"
    version = "0.1.0"
    hash = "sha256:…"

`hash` covers every file in the pack except Python's byte-code caches: SHA-256 over lines
`<sha256 of the file>  <path>`, sorted by path, as `sha256sum` prints them.
"""

from __future__ import annotations

import hashlib
import os
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from pernocta import files
from pernocta.semver import SEMVER
from pernocta.store.codecs import FieldSpec, Text, emit_field_lines, parse_fields
from pernocta.store.manifest import PACK_ID
from pernocta.store.problems import LoadError, Location, Problem

LOCK = "packs.lock"
FORMAT = 1
HEADER = "# pernocta pack lock. Written by pernocta; do not edit by hand (ADR 0014).\n"


@dataclass(frozen=True, slots=True)
class Locked:
    id: str
    version: str
    hash: str


ENTRY = (
    FieldSpec("id", PACK_ID, required=True),
    FieldSpec("version", Text(pattern=SEMVER, what="a semver version"), required=True),
    FieldSpec("hash", Text(pattern=r"sha256:[0-9a-f]{64}", what="a sha256 hash"), required=True),
)


def tree_hash(root: Path) -> str:
    """The content hash of a pack directory."""
    lines: list[str] = []
    for directory, subdirectories, names in files.walk(root):
        subdirectories[:] = sorted(d for d in subdirectories if d != "__pycache__")
        for name in names:
            if name.endswith((".pyc", ".pyo")):
                continue
            path = Path(directory, name)
            digest = hashlib.sha256(files.read_bytes(path)).hexdigest()
            lines.append(f"{digest}  {path.relative_to(root).as_posix()}\n")
    listing = "".join(sorted(lines, key=lambda line: line.split("  ", 1)[1]))
    return "sha256:" + hashlib.sha256(listing.encode("utf-8")).hexdigest()


def render_lock(entries: Iterable[Locked]) -> str:
    blocks = [
        "[[pack]]\n" + "\n".join(emit_field_lines(entry, ENTRY, ())) + "\n"
        for entry in sorted(entries, key=lambda e: e.id)
    ]
    return HEADER + "\n" + f"format = {FORMAT}\n" + "".join("\n" + block for block in blocks)


def read_lock(pernocta_dir: Path) -> tuple[tuple[Locked, ...], bool] | None:
    """The lock's entries, and whether the file is canonical. None if there is no lock.

    Raises LoadError for a lock that can't be read, for example after a merge conflict.
    """
    path = pernocta_dir / LOCK
    if not files.is_file(path):
        return None
    display = Location(file=Path(LOCK))
    try:
        text = files.read_bytes(path).decode("utf-8")
        data = tomllib.loads(text)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise LoadError([Problem(display, f"cannot read: {error}")]) from error
    problems: list[Problem] = []
    for key in sorted(set(data) - {"format", "pack"}):
        problems.append(Problem(display, f"unexpected top-level key {key!r}"))
    format_version = data.get("format")
    if isinstance(format_version, bool) or format_version != FORMAT:  # `true == 1` in Python
        problems.append(Problem(display, f"`format` must be {FORMAT}"))
    raw_entries = data.get("pack", [])
    if not isinstance(raw_entries, list):
        raise LoadError([*problems, Problem(display, "`pack` must be an array of tables")])
    entries: list[Locked] = []
    for position, raw in enumerate(cast(list[object], raw_entries), start=1):
        if not isinstance(raw, dict):
            problems.append(Problem(display, f"entry {position} is not a table"))
            continue
        kwargs, errors = parse_fields(cast(dict[str, Any], raw), ENTRY)
        problems.extend(
            Problem(Location(file=Path(LOCK), field=f"pack[{position}].{key}"), message)
            for key, message in errors
        )
        if not errors:
            entries.append(Locked(**kwargs))
    ids = [entry.id for entry in entries]
    for pack_id in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(Problem(display, f"pack {pack_id!r} is locked more than once"))
    if problems:
        raise LoadError(problems)
    return tuple(entries), text == render_lock(entries)


def write_lock(pernocta_dir: Path, entries: Iterable[Locked]) -> bool:
    """Write the lock canonically. Returns whether the file changed."""
    path = pernocta_dir / LOCK
    data = render_lock(entries).encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return False
    temporary = path.with_name(f".{LOCK}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
    return True
