"""The TypeScript pack (packs/typescript/, ADR 0030 §1–§2): bindings to modules, exports and
members, and the imports between modules. The grammars are the `tree-sitter-typescript`
wheel's."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta import api
from pernocta.code.bindings import (
    BindingScheme,
    Definition,
    DefinitionIndex,
    Partial,
    SourceFile,
)
from pernocta.code.edges import EdgeScheme, Import
from pernocta.packapi.testing import check_pack
from pernocta.registry.code import load_code
from pernocta.store.packs import load_pack
from tests.support import REPO, locked
from tests.support.records import add

PACKS = REPO / "packs"
PACK = PACKS / "typescript" / "0.1.0"

SCENE = """\
import { Store } from "./store";
import type { Options } from "@/options";
import * as path from "node:path";

export function diffScene(a: Store): number {
  return a.size;
}

export class Scene {
  load() {
    return import("./lazy");
  }
  size = 0;
}

function local() {}
export { local as renamed };
export default Scene;
export namespace Shapes {
  export const square = 4;
}
export const make = () => require("./factory");
"""
APP = """\
import React from "react";
import { diffScene } from "../core";
import Scene from "../core/scene.js";
export { Store } from "../core/store";
export type { Options } from "../options";
export const App = () => <div>{diffScene(new Scene() as any)}</div>;
"""
SETTINGS = {"paths": {"@/*": ["src/*"]}}


def _code() -> tuple[BindingScheme, EdgeScheme]:
    code = load_code(load_pack(PACK).pack)
    return code.bindings["typescript"], code.edges["typescript"]


def _definitions(path: str, source: str) -> list[Definition]:
    bindings, _ = _code()
    found = bindings.definitions(SourceFile(path, source.encode(), SETTINGS))
    return list(found.definitions if isinstance(found, Partial) else found)


def _imports(path: str, source: str) -> list[Import]:
    _, edges = _code()
    return list(edges.imports(SourceFile(path, source.encode(), SETTINGS)))


def test_the_pack_loads() -> None:
    check_pack(PACK, strict=True)


def test_definitions() -> None:
    found = [
        (d.kind, d.symbol.partition("#")[2], d.parent)
        for d in _definitions("src/core/scene.ts", SCENE)
    ]
    m = "src/core/scene"
    assert found == [
        ("module", "", None),
        ("function", "diffScene", m),
        ("class", "Scene", m),
        ("method", "Scene.load", f"{m}#Scene"),
        ("field", "Scene.size", f"{m}#Scene"),
        ("function", "renamed", m),  # `local`, exported by another name
        ("default", "default", m),
        ("namespace", "Shapes", m),
        ("variable", "Shapes.square", f"{m}#Shapes"),
        ("variable", "make", m),
    ]
    assert found[0] and _definitions("src/core/scene.ts", SCENE)[0].symbol == m


def test_module_names() -> None:
    def module(path: str) -> str | None:
        found = _definitions(path, "")
        return found[0].symbol if found else None

    assert module("src/a.ts") == "src/a"
    assert module("src/a.d.ts") == "src/a"
    assert module("src/ui/app.tsx") == "src/ui/app"
    assert module("lib/x.mjs") == "lib/x"
    assert module("src/styles.css") is None


def test_resolve() -> None:
    bindings, _ = _code()
    index = DefinitionIndex(
        {
            "src/core/scene.ts": tuple(_definitions("src/core/scene.ts", SCENE)),
            "src/core/index.ts": tuple(_definitions("src/core/index.ts", "export {};\n")),
        }
    )

    def answer(symbol: str) -> str:
        return bindings.resolve(symbol, index).answer.value

    assert answer("src/core/scene") == "yes"
    assert answer("src/core") == "yes"  # its index
    assert answer("src/core/scene#Scene.load") == "yes"
    assert answer("src/core/scene#Shapes.square") == "yes"
    assert answer("src/core/scene#local") == "no"  # not exported by that name
    assert answer("src/core/other#X") == "no"
    assert answer("src/core/scene#a#b") == "no"
    partial = DefinitionIndex(index.definitions, {"src/core/scene.ts": "syntax errors"})
    assert bindings.resolve("src/core/scene#Gone", partial).answer.value == "unknown"


def test_imports() -> None:
    scene = [
        (i.source, i.targets, i.specifier, i.phase) for i in _imports("src/core/scene.ts", SCENE)
    ]
    m = "src/core/scene"
    assert scene == [
        (m, ("src/core/store#Store", "src/core/store"), "./store", "load"),
        (m, ("src/options#Options", "src/options"), "@/options", "build"),
        (m, (), "node:path", "load"),  # a package, or the runtime's: outside the project
        (f"{m}#Scene.load", ("src/core/lazy",), "./lazy", "run"),
        (f"{m}#make", ("src/core/factory",), "./factory", "run"),
    ]
    app = [(i.source, i.targets, i.specifier, i.phase) for i in _imports("src/ui/app.tsx", APP)]
    a = "src/ui/app"
    assert app == [
        (a, (), "react", "load"),
        (a, ("src/core#diffScene", "src/core"), "../core", "load"),
        (a, ("src/core/scene#default", "src/core/scene"), "../core/scene.js", "load"),
        (a, ("src/core/store#Store", "src/core/store"), "../core/store", "load"),  # re-exported
        (a, ("src/options#Options", "src/options"), "../options", "build"),
    ]


def test_settings() -> None:
    bindings, _ = _code()
    problems = bindings.settings_problems
    assert (
        problems({"include": ["src/**/*.ts"], "base_url": ".", "paths": {"@/*": ["src/*"]}}) == []
    )
    assert problems({"colour": 1, "base_url": "/abs", "paths": {"a*b*": ["x"]}}) == [
        "unknown key 'colour'",
        '`base_url` is a relative directory, such as "."',
        "`paths` maps patterns to lists of paths, each with at most one `*`, such as "
        '{ "@/*" = ["src/*"] }',
    ]
    based = _imports_with("src/a.ts", 'import "lib/x";\nimport "react";\n', {"base_url": "src"})
    assert [i.targets for i in based] == [("src/lib/x",), ("src/react",)]


def _imports_with(path: str, source: str, settings: dict[str, object]) -> list[Import]:
    _, edges = _code()
    return list(edges.imports(SourceFile(path, source.encode(), settings)))


# ---- in a project


@pytest.fixture
def project(tmp_path: Path) -> api.Session:
    root = tmp_path / "repo"
    for path, text in {
        "src/core/scene.ts": SCENE,
        "src/core/store.ts": "export class Store { size = 0; }\n",
        "src/core/index.ts": 'export { diffScene } from "./scene";\n',
        "src/options.ts": "export interface Options { fast: boolean }\n",
        "src/ui/app.tsx": APP,
    }.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, "utf-8")
    api.init(root)
    config = root / "pernocta" / "pernocta.toml"
    config.write_text(
        config.read_text("utf-8").replace(
            "[packs]\n",
            '[packs]\ntypescript = "*"\n\n[pack.typescript]\n'
            'include = ["src/**/*.ts", "src/**/*.tsx"]\npaths = { "@/*" = ["src/*"] }\n',
        ),
        "utf-8",
    )
    session = api.open_project(root, PACKS)
    locked(session)
    return session


def test_bindings_in_a_project(project: api.Session) -> None:
    for name, binding in (
        ("core", "typescript:src/core"),
        ("scene", "typescript:src/core/scene#Scene"),
        ("store", "typescript:src/core/store"),
        ("options", "typescript:src/options#Options"),
        ("app", "typescript:src/ui/app"),
    ):
        add(
            project,
            "element",
            {"name": name, "binds": [binding], "lifecycle_status": "implementation"},
        )
    codes = sorted({f.code for f in project.load().findings})
    assert "D1" not in codes and "D9" not in codes and "K11" not in codes
    code = project.load().code
    assert code is not None
    imports = code.imports["typescript"]
    assert imports.unknown == {}
    resolved = [code.target("typescript", i) for i in imports.imports["src/ui/app.tsx"]]
    assert resolved == [
        None,
        "src/core",
        "src/core/scene#default",
        "src/core/store#Store",
        "src/options#Options",
    ]
