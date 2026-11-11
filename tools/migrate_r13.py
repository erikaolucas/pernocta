"""One-off migration to record-format revisions 13 and 14 (ADR 0026, ADR 0027).

    uv run python tools/migrate_r13.py project <pernocta dir>
    uv run python tools/migrate_r13.py pack <pack version dir>

- Template contexts become one directory per template. Each template root becomes the
  template's name and is dropped; its children become the template's top-level elements.
- Each instance root in the model becomes an instance record, `T-` with the root's eight
  characters, and is dropped; `templates` entries name the instance instead of the root.
- `parents` becomes `parent`; an element left with two parents stops the migration.
- `transient` goes; views lose `boxes` and `instances`.

Files are read with tomllib as raw tables, changed, and written canonically by the store.
"""

from __future__ import annotations

import sys
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

from pernocta import authoring
from pernocta.model.model import Model
from pernocta.store.files import PACK_HEADER
from pernocta.store.specs import MODEL_SPECS, TEMPLATE_SPECS
from pernocta.store.store import ModelStore
from pernocta.store.templates import render

type Table = dict[str, Any]
STEMS = ("elements", "ports", "connections", "invariants", "views", "kinds", "types")


def _read(directory: Path) -> dict[str, list[Table]]:
    found: dict[str, list[Table]] = {}
    for stem in STEMS:
        path = directory / f"{stem}.toml"
        if path.is_file():
            found[stem] = next(iter(tomllib.loads(path.read_text("utf-8")).values()))
    return found


def _single_parent(table: Table) -> None:
    parents = table.pop("parents", [])
    if len(parents) > 1:
        raise SystemExit(f"{table['id']} has parents {parents}: choose one by hand first")
    if parents:
        table["parent"] = parents[0]


def _templates(raw: dict[str, list[Table]]) -> tuple[dict[str, list[Table]], dict[str, str]]:
    """The template context with roots dropped, and each record's template name."""
    elements = {e["id"]: e for e in raw.get("elements", [])}
    roots = {key: e["name"] for key, e in elements.items() if not e.get("parents")}

    def root_of(key: str) -> str:
        while elements[key].get("parents"):
            key = elements[key]["parents"][0]
        return key

    template_of: dict[str, str] = {}
    out: dict[str, list[Table]] = {}
    for table in raw.get("elements", []):
        if table["id"] in roots:
            continue
        table.pop("transient", None)
        template_of[table["id"]] = roots[root_of(table["id"])]
        out.setdefault("elements", []).append(table)
    for table in raw.get("ports", []):
        if table["element"] in roots:
            raise SystemExit(f"port {table['id']} is on template root {table['element']}")
        template_of[table["id"]] = template_of[table["element"]]
        out.setdefault("ports", []).append(table)
    for table in raw.get("connections", []):
        template_of[table["id"]] = template_of[table["from"]]
        out.setdefault("connections", []).append(table)
    for table in raw.get("invariants", []):
        refs = sorted({*table.get("from", []), *table.get("to", []), *table.get("within", [])})
        template_of[table["id"]] = template_of[refs[0]]
        out.setdefault("invariants", []).append(table)
    for table in out.get("elements", []):
        table["parents"] = [p for p in table.get("parents", []) if p not in roots]
        _single_parent(table)
    for records in out.values():
        for table in records:
            if table.get("templates"):
                raise SystemExit(f"{table['id']} follows a template: migrate it by hand")
    return out, template_of


def _model(raw: dict[str, list[Table]], owner_roots: dict[str, dict[str, str]]) -> Table:
    """The model with instance roots replaced by instance records."""

    def instance_id(root: str) -> str:
        return "T-" + root[2:]

    instance_roots: dict[str, str] = {}  # instance root → template `<owner>:<name>`
    for table in raw.get("elements", []):
        for entry in table.get("templates", []):
            if "root" not in entry:
                owner, _, key = entry["of"].partition(":")
                instance_roots[table["id"]] = f"{owner}:{owner_roots[owner][key]}"
    out: dict[str, list[Table]] = {}
    for stem in STEMS:
        for table in raw.get(stem, []):
            if stem == "elements" and table["id"] in instance_roots:
                continue
            if stem == "ports" and table["element"] in instance_roots:
                raise SystemExit(f"port {table['id']} is on instance root {table['element']}")
            entries = [
                {"of": e["of"], "instance": instance_id(e["root"])}
                for e in table.get("templates", [])
                if "root" in e
            ]
            if "templates" in table:
                table["templates"] = entries
                if not entries:
                    del table["templates"]
            if stem == "elements":
                table.pop("transient", None)
                table["parents"] = [p for p in table.get("parents", []) if p not in instance_roots]
                _single_parent(table)
            if stem == "views":
                table.pop("boxes", None)
                table.pop("instances", None)
                for field in ("elements", "expanded", "hidden"):
                    if field in table:
                        table[field] = [e for e in table[field] if e not in instance_roots]
            out.setdefault(stem, []).append(table)
    out["instances"] = [
        {"id": instance_id(root), "template": template}
        for root, template in sorted(instance_roots.items())
    ]
    return out


def _build(specs: Any, tables: dict[str, list[Table]]) -> Model:
    collections: dict[str, dict[str, Any]] = {}
    for spec in specs:
        records = [authoring.build(spec, t) for t in tables.get(spec.stem, [])]
        collections[spec.stem] = {authoring.key_of(spec.type, r): r for r in records}
    return Model(**collections)  # pyright: ignore[reportArgumentType]


def _template_context(directory: Path) -> tuple[Model, dict[str, str]]:
    """A template context migrated in memory, and its old root IDs → template names."""
    raw = _read(directory)
    roots = {e["id"]: e["name"] for e in raw.get("elements", []) if not e.get("parents")}
    tables, template_of = _templates(raw)
    return replace(_build(TEMPLATE_SPECS, tables), template_of=template_of), roots


def main(argv: list[str]) -> int:
    kind, target = argv[0], Path(argv[1])
    if kind == "pack":  # written here: the store never writes packs
        directory = target / "templates"
        templates, _ = _template_context(directory)
        for stem in STEMS:
            (directory / f"{stem}.toml").unlink(missing_ok=True)
        for path, text in render(templates, directory, PACK_HEADER).items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, "utf-8")
        return 0
    templates, roots = _template_context(target / "templates")
    owners = {"custom": roots}
    for pack in argv[2:]:  # pack version directories whose templates the model follows
        owners[Path(pack).parent.name] = _template_context(Path(pack) / "templates")[1]
    model = _build(MODEL_SPECS, _model(_read(target / "model"), owners))
    for stem in STEMS:
        (target / "templates" / f"{stem}.toml").unlink(missing_ok=True)
    ModelStore(target).save(model, templates)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
