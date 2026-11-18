"""The Python pack (packs/python/) and drift between model and code (ADR 0020 §5): D1, D4,
D8, K16, and code locations in `get`. The grammar is the `tree-sitter-python` wheel's."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
import tree_sitter
import tree_sitter_python

from pernocta import api
from pernocta.code import grammars
from pernocta.code.bindings import Definition, DefinitionIndex, Partial, SourceFile
from pernocta.code.edges import Import
from pernocta.packapi.testing import check_pack
from pernocta.registry.code import load_code
from pernocta.store.packs import load_pack
from tests.support import REPO, locked
from tests.support.python import PACKS, STORE, configure, element, python_project
from tests.support.records import change

PACK = PACKS / "python" / "0.1.0"


@pytest.fixture(autouse=True)
def python() -> Iterator[None]:
    previous = grammars.use(
        grammars.Preloaded({"python": tree_sitter.Language(tree_sitter_python.language())})
    )
    yield
    grammars.use(previous)


@pytest.fixture
def project(tmp_path: Path) -> api.Session:
    return python_project(tmp_path / "repo")


def _codes(session: api.Session, *codes: str) -> list[tuple[str, str, str]]:
    return [
        (f.code, str(f.severity), f.message) for f in session.load().findings if f.code in codes
    ]


# ---- the pack on its own


def _definitions(path: str, source: str, settings: dict[str, object]) -> list[Definition]:
    scheme = load_code(load_pack(PACK).pack).bindings["python"]
    found = scheme.definitions(SourceFile(path, source.encode(), settings))
    return list(found.definitions if isinstance(found, Partial) else found)


def test_the_pack_loads() -> None:
    check_pack(PACK, strict=True)


def test_definitions() -> None:
    definitions = _definitions("src/app/store.py", STORE, {"roots": ["src"]})
    shown = [(d.kind, d.symbol, d.parent) for d in definitions]
    assert shown == [
        ("module", "app.store", None),
        ("variable", "app.store:LIMIT", "app.store"),
        ("class", "app.store:Stats", "app.store"),
        ("variable", "app.store:Stats.inserted", "app.store:Stats"),
        ("class", "app.store:Store", "app.store"),
        ("variable", "app.store:Store.kind", "app.store:Store"),
        ("method", "app.store:Store.__init__", "app.store:Store"),
        ("method", "app.store:Store.put", "app.store:Store"),
        ("class", "app.store:Store.Error", "app.store:Store"),
        ("variable", "app.store:FAST", "app.store"),
    ]
    stats = definitions[2]
    # The decorator is part of the definition; the name is where an editor jumps.
    assert (stats.range.start.line, stats.name_range.start.line) == (9, 10)
    assert stats.name_range.start.column == 7


def test_module_names() -> None:
    def module(path: str, roots: list[str] | None = None) -> str | None:
        found = _definitions(path, "", {} if roots is None else {"roots": roots})
        return found[0].symbol if found else None

    assert module("src/app/__init__.py") == "app"
    assert module("src/app/sub/mod.py") == "app.sub.mod"
    assert module("tools/run.py") == "tools.run"  # the default roots include "."
    assert module("src/app/mod.py", ["."]) == "src.app.mod"
    assert module("src/my-app/mod.py", ["src"]) is None


def test_resolve() -> None:
    scheme = load_code(load_pack(PACK).pack).bindings["python"]
    definitions = tuple(_definitions("src/app/store.py", STORE, {}))
    index = DefinitionIndex({"src/app/store.py": definitions})
    assert scheme.resolve("app.store:Store.put", index).answer.value == "yes"
    assert scheme.resolve("app.store", index).definitions[0].kind == "module"
    assert scheme.resolve("app.store:Gone", index).answer.value == "no"
    assert scheme.resolve("app.other:X", index).answer.value == "no"
    assert scheme.resolve("app.store:Store.put.helper", index).answer.value == "no"
    assert scheme.resolve("app store", index).answer.value == "no"
    partial = DefinitionIndex(
        {"src/app/store.py": definitions},
        {"src/app/store.py": "syntax errors"},
    )
    assert scheme.resolve("app.store:Gone", partial).answer.value == "unknown"


IMPORTS = """\
\"\"\"Imports of every kind.\"\"\"
from __future__ import annotations
import os
import app.util as u, json
from . import util
from .util import first, second as two
from .. import above
from app.store import *
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.store import Store
else:
    import collections


class Cache:
    from app import util as nested

    def load(self):
        import pickle

        def inner():
            from app.util import second
"""


def _imports(path: str, source: str) -> list[Import]:
    scheme = load_code(load_pack(PACK).pack).edges["python"]
    return list(scheme.imports(SourceFile(path, source.encode(), {"roots": ["src"]})))


def test_imports() -> None:
    found = [
        (i.source, i.targets, i.specifier, i.phase) for i in _imports("src/app/mod.py", IMPORTS)
    ]
    module, cache = "app.mod", "app.mod:Cache"
    assert found == [
        (module, ("os",), "os", "load"),
        (module, ("app.util",), "app.util", "load"),
        (module, ("json",), "json", "load"),
        (module, ("app:util", "app.util", "app"), ".", "load"),
        (module, ("app.util:first", "app.util.first", "app.util"), ".util", "load"),
        (module, ("app.util:second", "app.util.second", "app.util"), ".util", "load"),
        (module, ("above",), "..", "load"),  # the top level, from a top-level package
        (module, ("app.store",), "app.store", "load"),  # `*`
        (module, ("typing:TYPE_CHECKING", "typing.TYPE_CHECKING", "typing"), "typing", "load"),
        (module, ("app.store:Store", "app.store.Store", "app.store"), "app.store", "build"),
        (module, ("collections",), "collections", "load"),
        (cache, ("app:util", "app.util", "app"), "app", "load"),
        (f"{cache}.load", ("pickle",), "pickle", "run"),
        # `inner` isn't a definition, so its import is `load`'s.
        (f"{cache}.load", ("app.util:second", "app.util.second", "app.util"), "app.util", "run"),
    ]
    first = _imports("src/app/mod.py", IMPORTS)[0]
    assert (first.range.start.line, first.range.end.line) == (3, 3)


def test_relative_imports_from_a_package() -> None:
    package = _imports("src/app/sub/__init__.py", "from . import x\nfrom .. import y\n")
    assert [i.targets for i in package] == [
        ("app.sub:x", "app.sub.x", "app.sub"),
        ("app:y", "app.y", "app"),
    ]
    beyond = _imports("src/app/__init__.py", "from ... import z\n")
    assert [i.targets for i in beyond] == [()]  # above the top level


def test_import_targets_resolve_in_the_project(project: api.Session) -> None:
    code = project.dir.parent / "src" / "app"
    (code / "uses.py").write_text(
        "import sqlite3\nfrom app.store import Store\nfrom app import util\n", "utf-8"
    )
    index = project.load().code
    assert index is not None
    imports = index.imports["python"].imports["src/app/uses.py"]
    assert [index.target("python", i) for i in imports] == [None, "app.store:Store", "app.util"]


# ---- drift in a project


def test_unmapped_code_is_d4(project: api.Session) -> None:
    found = _codes(project, "D4")
    assert found == [
        (
            "D4",
            "info",
            "no element binds LIMIT, Stats, Store, FAST: 4 of the 4 top-level definitions here",
        ),
        ("D4", "info", "no element binds first, second: 2 of the 2 top-level definitions here"),
    ]
    element(project, "store", "python:app.store:Store")
    element(project, "util", "python:app.util")
    assert _codes(project, "D4") == [
        ("D4", "info", "no element binds LIMIT, Stats, FAST: 3 of the 4 top-level definitions here")
    ]
    findings = [f for f in project.load().findings if f.code == "D4"]
    assert findings[0].location.file == Path("../src/app/store.py")
    assert findings[0].location.line == 6

    config = project.dir / "pernocta.toml"
    config.write_text(config.read_text("utf-8") + '\n[unmapped]\nexclude = ["src/app/store.py"]\n')
    assert _codes(project, "D4") == []


def test_bindings_to_nothing_are_d1_graded_by_lifecycle(project: api.Session) -> None:
    element(project, "built", "python:app.store:Gone", status="implementation")
    element(project, "planned", "python:app.store:Later", status="design")
    element(project, "unstated", "python:app.missing")
    element(project, "gone", "path:data/old.sql", status="decommissioned")
    element(project, "schema", "path:data/*.sql", status="maintenance")
    assert sorted(_codes(project, "D1")) == [
        (
            "D1",
            "error",
            "binding python:app.store:Gone names nothing: module app.store defines no Gone "
            "(lifecycle: implementation)",
        ),
        ("D1", "info", "binding path:data/old.sql matches no file (lifecycle: decommissioned)"),
        (
            "D1",
            "info",
            "binding python:app.store:Later names nothing: module app.store defines no Later "
            "(lifecycle: design)",
        ),
        (
            "D1",
            "warning",
            "binding python:app.missing names nothing: no module app.missing "
            "(lifecycle: not stated)",
        ),
    ]


def test_an_unreadable_file_makes_d1_a_possibility(project: api.Session) -> None:
    root = project.dir.parent
    (root / "src" / "app" / "broken.py").write_text("def ok():\n    pass\n\ndef (:\n", "utf-8")
    element(project, "broken", "python:app.broken:later", status="implementation")
    element(project, "fine", "python:app.broken:ok", status="implementation")
    (finding,) = _codes(project, "D1")
    assert finding[:2] == ("D1", "warning")
    assert "may name nothing" in finding[2] and "syntax errors" in finding[2]


def test_ties_are_d8(project: api.Session) -> None:
    a = element(project, "a", "python:app.util")
    b = element(project, "b", "python:app.util")
    (tie,) = [f for f in project.load().findings if f.code == "D8"]
    assert str(tie.severity) == "warning" and "python:app.util" in tie.message
    assert {tie.location.record, *(e for e in (a, b) if e in tie.message)} == {a, b}
    # The innermost binding wins, and a symbol beats a path: no tie.
    change(project, b, binds=["python:app.util:first"])
    element(project, "c", "path:src/app/util.py")
    assert _codes(project, "D8") == []
    # Among globs, the more specific wins; two equally specific ones tie.
    element(project, "d", "path:data/schema.sql")
    element(project, "e", "path:data/*.sql")
    assert _codes(project, "D8") == []
    element(project, "f", "path:data/schema.sql")
    (tie,) = [f for f in project.load().findings if f.code == "D8"]
    assert "data/schema.sql" in tie.message
    assert a not in tie.message and tie.location.record != a


def test_code_locations_in_get(project: api.Session) -> None:
    store = element(project, "store", "python:app.store:Store", "path:data/schema.sql")
    code = project.get(store).neighbourhood["code"]
    by_binding = {c["binding"]: c for c in code}
    (location,) = by_binding["python:app.store:Store"]["locations"]
    assert by_binding["python:app.store:Store"]["resolves"] == "yes"
    assert location["file"] == "src/app/store.py"
    assert location["kind"] == "class"
    assert location["range"]["start"] == {"line": 14, "column": 1}
    assert location["name_range"] == {
        "start": {"line": 14, "column": 7},
        "end": {"line": 14, "column": 12},
    }
    assert location["uri"].startswith("file://")
    (sql,) = by_binding["path:data/schema.sql"]["locations"]
    assert (sql["file"], sql["range"]) == ("data/schema.sql", None)


def test_settings_the_pack_refuses_are_k16(project: api.Session) -> None:
    configure(project.dir.parent, 'include = "src"\nroots = "src"\nflavour = 1\n')
    messages = sorted(m for _, _, m in _codes(project, "K16"))
    assert messages == [
        "`[pack.python]`: `include` is a list of globs",
        '`[pack.python]`: `roots` is a list of relative directories, such as ["src"]',
        "`[pack.python]`: unknown key 'flavour'",
    ]
    configure(project.dir.parent, 'include = ["../outside/*.py"]\n')
    assert "globs are relative" in _codes(project, "K16")[0][2]


def test_bindings_nothing_can_check_are_d9(project: api.Session) -> None:
    built = element(project, "built", "python:app.store:Gone", status="implementation")
    element(project, "planned", "python:app.store:Later", status="design")
    previous = grammars.use(grammars.Preloaded({}))
    try:
        found = [f for f in project.load().findings if f.code in ("D1", "D4", "D9", "K15")]
    finally:
        grammars.use(previous)
    # Not even a planned element's binding can be checked without its pack working.
    assert sorted((f.code, str(f.severity)) for f in found) == [
        ("D9", "error"),
        ("D9", "error"),
        ("K15", "warning"),
    ]
    assert "grammars 'python' can't be loaded" in found[0].message
    assert built in {f.location.record for f in found}

    # A pack whose code implements neither of its capabilities: K11 for each, and D9.
    packs = project.dir.parent / "packs"
    shutil.copytree(PACKS, packs)
    (packs / "python" / "0.1.0" / "code" / "python_code.py").write_text(
        "from pernocta.packapi import Registrar\n\n\ndef register(pack: Registrar) -> None:\n"
        "    pass\n",
        "utf-8",
    )
    session = api.open_project(project.dir, packs)
    locked(session)
    codes = sorted(f.code for f in session.load().findings if f.code in ("D9", "K11"))
    assert codes == ["D9", "D9", "K11", "K11"]  # `binding` and `edges`


# ---- the model's size beside its code (ADR 0031 §2)


def test_the_stand_in_carries_the_real_code() -> None:
    stand_in = REPO / "tests" / "packs" / "quakelog" / "python" / "0.1.0" / "code"
    real = PACK / "code" / "python_code.py"
    assert (stand_in / "python_code.py").read_bytes() == real.read_bytes()
