"""`pernocta.toml` (record-format §8). Only the keys the store needs are interpreted here."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from pernocta import files
from pernocta.model.names import is_registry_name
from pernocta.semver import check_range
from pernocta.store.manifest import check_pack_id
from pernocta.store.problems import LoadError, Location, Problem
from pernocta.store.specs import SPECS_BY_TYPE

FORMAT = 1
MAX_SHARD_KEY_LENGTH = 8


@dataclass(frozen=True)
class Config:
    format: int
    name: str | None
    root: Path  # the project root, absolute
    shards: Mapping[str, int]  # record type → shard key length
    packs: Mapping[str, str]  # pack ID → version range (ADR 0014 §6)
    pack_config: Mapping[str, Mapping[str, Any]]  # `[pack.<id>]`, validated by each pack
    # `[conventions.kinds]`: whatever has the key kind must also have these (ADR 0015 §7).
    kind_conventions: Mapping[str, frozenset[str]]
    raw: Mapping[str, Any]
    unmapped_exclude: tuple[str, ...] = ()  # `[unmapped] exclude`: never reported as D4


def _table(
    value: object, where: str, problems: list[Problem], location: Location
) -> dict[str, object]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        problems.append(Problem(location, f"`{where}` must be a table"))
        return {}
    return cast(dict[str, object], value)


def load_config(pernocta_dir: Path) -> Config:
    path = pernocta_dir / "pernocta.toml"
    location = Location(file=Path("pernocta.toml"))
    if not files.is_file(path):
        raise LoadError([Problem(location, f"no pernocta.toml in {pernocta_dir}")])
    try:
        data = tomllib.loads(files.read_text(path))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise LoadError([Problem(location, f"cannot read: {error}")]) from error

    problems: list[Problem] = []
    format_version = data.get("format")
    if isinstance(format_version, bool) or not isinstance(format_version, int):
        problems.append(Problem(location, "`format` must be an integer"))
        format_version = FORMAT
    elif format_version > FORMAT:
        problems.append(
            Problem(
                location, f"format {format_version} is newer than this pernocta supports ({FORMAT})"
            )
        )
    elif format_version < 1:
        problems.append(Problem(location, f"unknown format {format_version}"))

    project = _table(data.get("project"), "project", problems, location)
    root = project.get("root", "..")
    if not isinstance(root, str):
        problems.append(Problem(location, "`project.root` must be a string"))
        root = ".."
    name = project.get("name")
    if name is not None and not isinstance(name, str):
        problems.append(Problem(location, "`project.name` must be a string"))
        name = None

    model = _table(data.get("model"), "model", problems, location)
    shards: dict[str, int] = {}
    for record_type, length in _table(
        model.get("shards"), "model.shards", problems, location
    ).items():
        spec = SPECS_BY_TYPE.get(record_type)
        if spec is None or spec.id_prefix is None:
            problems.append(
                Problem(location, f"`model.shards`: {record_type!r} is not an ID-keyed record type")
            )
        elif (
            isinstance(length, bool)
            or not isinstance(length, int)
            or not 0 <= length <= MAX_SHARD_KEY_LENGTH
        ):
            problems.append(
                Problem(
                    location,
                    f"`model.shards.{record_type}` must be an integer "
                    f"from 0 to {MAX_SHARD_KEY_LENGTH}",
                )
            )
        elif length:
            shards[record_type] = length

    packs, pack_config = _packs(data, problems, location)
    conventions = _kind_conventions(data, problems, location)
    unmapped = _table(data.get("unmapped"), "unmapped", problems, location)
    exclude: object = unmapped.get("exclude", [])
    if not isinstance(exclude, list) or not all(
        isinstance(g, str) for g in cast(list[object], exclude)
    ):
        problems.append(Problem(location, "`unmapped.exclude` must be a list of globs"))
        exclude = []
    excluded = tuple(cast(list[str], exclude))

    if problems:
        raise LoadError(problems)
    return Config(
        format=format_version,
        name=name,
        root=(pernocta_dir / root).resolve(),
        shards=shards,
        packs=packs,
        pack_config=pack_config,
        kind_conventions=conventions,
        raw=data,
        unmapped_exclude=excluded,
    )


def _packs(
    data: Mapping[str, object], problems: list[Problem], location: Location
) -> tuple[dict[str, str], dict[str, Mapping[str, Any]]]:
    """`[packs]`: the packs the project uses directly; `[pack.<id>]`: their configuration."""
    for retired in ("plugins", "plugin"):
        if retired in data:
            problems.append(
                Problem(
                    location, f"`[{retired}]` is replaced by `[packs]` and `[pack.<id>]` (ADR 0014)"
                )
            )
    packs: dict[str, str] = {}
    for pack_id, version_range in _table(data.get("packs"), "packs", problems, location).items():
        if (message := check_pack_id(pack_id)) is not None:
            problems.append(Problem(location, f"`packs`: {message}"))
        elif not isinstance(version_range, str) or not version_range.strip():
            problems.append(Problem(location, f"`packs.{pack_id}` must be a version range string"))
        elif (message := check_range(version_range)) is not None:
            problems.append(Problem(location, f"`packs.{pack_id}`: {message}"))
        else:
            packs[pack_id] = version_range
    pack_config: dict[str, Mapping[str, Any]] = {}
    for pack_id, table in _table(data.get("pack"), "pack", problems, location).items():
        if pack_id not in packs:
            problems.append(
                Problem(location, f"`[pack.{pack_id}]` configures a pack not in `[packs]`")
            )
        elif not isinstance(table, dict):
            problems.append(Problem(location, f"`pack.{pack_id}` must be a table"))
        else:
            pack_config[pack_id] = cast(dict[str, Any], table)
    return packs, pack_config


def _kind_conventions(
    data: Mapping[str, object], problems: list[Problem], location: Location
) -> dict[str, frozenset[str]]:
    conventions = _table(data.get("conventions"), "conventions", problems, location)
    for key in sorted(set(conventions) - {"kinds"}):
        problems.append(Problem(location, f"`conventions.{key}` is not a known convention"))
    found: dict[str, frozenset[str]] = {}
    table = _table(conventions.get("kinds"), "conventions.kinds", problems, location)
    for kind, required in table.items():
        names: list[object] = cast(list[object], required) if isinstance(required, list) else []
        if (
            not is_registry_name(kind)
            or not isinstance(required, list)
            or not all(isinstance(n, str) and is_registry_name(n) for n in names)
        ):
            problems.append(
                Problem(location, f"`conventions.kinds.{kind}` must list connection kind names")
            )
            continue
        found[kind] = frozenset(cast(list[str], names))
    return found
