"""Kinds as one restricted type system (ADR 0015): hierarchies, sorts, and their checks."""

from __future__ import annotations

from pathlib import Path

from pernocta import format_version
from pernocta.registry import RegistryResult, assemble
from pernocta.sets.hierarchy import Hierarchy
from pernocta.store import ModelStore
from pernocta.store.packs import load_pack
from tests.support import PREAMBLE, REPO

TESTKIT = load_pack(REPO / "tests" / "packs" / "testkit" / "0.1.0").pack


def test_hierarchies_are_acyclic_graphs_asked_three_valued() -> None:
    h = Hierarchy({"x": ["a", "b"], "a": ["root"], "b": [], "root": []}, known={"x", "a", "b"})
    assert h.is_a("x", "root").yes  # through a, though root isn't known
    assert h.is_a("x", "b").yes
    assert h.is_a("b", "a").no
    assert h.is_a("x", "elsewhere").unknown_  # root's own parents aren't known
    assert h.up(["x"]) == {"x", "a", "b", "root"}
    assert h.descendants("root") == {"root", "a", "x"}
    loop = Hierarchy({"p": ["q"], "q": ["p"]})
    assert loop.cyclic("p") and loop.ancestors("p") == {"p", "q"}


def _project(project: Path, packs: str, conventions: str = "", **files: str) -> Path:
    (project / "pernocta.toml").write_text(
        f"{format_version.LINE}\n[packs]\n{packs}\n{conventions}", encoding="utf-8"
    )
    (project / "model").mkdir(exist_ok=True)
    for stem, body in files.items():
        (project / "model" / f"{stem}.toml").write_text(PREAMBLE + "\n" + body, encoding="utf-8")
    return project


def _assemble(project: Path) -> RegistryResult:
    return assemble(ModelStore(project).load(), [TESTKIT])


def _messages(result: RegistryResult) -> list[tuple[str, str, str]]:
    return [(f.code, str(f.location), f.message) for f in result.findings if f.code != "K13"]


KINDS = (
    '[[kind]]\nname = "custom.runnable"\napplies_to = [\n  "element",\n]\n'
    'includes = [\n  "testkit.component",\n]\n\n'
    '[[kind]]\nname = "custom.worker"\napplies_to = [\n  "element",\n]\n'
    'refines = [\n  "custom.runnable",\n  "testkit.queue",\n]\n\n'
    '[[kind]]\nname = "custom.urgent"\napplies_to = [\n  "connection",\n]\n'
    'refines = [\n  "testkit.interrupt",\n]\n'
)


def test_several_parents_and_includes(empty_project: Path) -> None:
    result = _assemble(_project(empty_project, 'testkit = "*"\n', kinds=KINDS))
    assert _messages(result) == []
    registry = result.registry
    # testkit.queue refines testkit.component, which custom.runnable includes:
    assert registry.is_kind("testkit.queue", "custom.runnable").yes
    assert registry.is_kind("custom.worker", "testkit.component").yes
    assert registry.is_kind("testkit.component", "custom.worker").no
    # Connection kinds: an urgent interrupt is a wait and a trigger.
    urgent = registry.hierarchy("connection").up(["custom.urgent"])
    assert {"testkit.wait", "trigger"} <= urgent
    assert "data" not in urgent  # the core decides nothing about trigger and data


def test_kinds_are_checked_by_sort(empty_project: Path) -> None:
    _project(
        empty_project,
        'testkit = "*"\n',
        '[conventions.kinds]\ntrigger = ["data", "testkit.queue"]\n',
        kinds='[[kind]]\nname = "custom.bad"\napplies_to = [\n  "connection",\n]\n'
        'refines = [\n  "testkit.component",\n]\n',
        elements='[[element]]\nid = "E-AAAAAAAA"\n'
        'kinds = { exact = ["testkit.wait"] }\nname = "a"\n',
        ports='[[port]]\nid = "P-AAAAAAAA"\nelement = "E-AAAAAAAA"\nname = "p"\n'
        'direction = "produces"\nkinds = { exact = ["testkit.queue"] }\n'
        "affected_by.nowhere = []\n",
        invariants='[[invariant]]\nid = "I-AAAAAAAA"\nkind = "testkit.component"\n'
        'shape = "no_cycle"\nwithin = [\n  "E-AAAAAAAA",\n]\n',
    )
    assert _messages(_assemble(empty_project)) == [
        (
            "K5",
            "model/elements.toml:6 [E-AAAAAAAA].kinds",
            "'testkit.wait' is a connection kind, not an element kind",
        ),
        (
            "K5",
            "model/invariants.toml:6 [I-AAAAAAAA].kind",
            "'testkit.component' is an element kind, not a connection kind",
        ),
        (
            "K5",
            "model/kinds.toml:6 [custom.bad].refines",
            "'testkit.component' is an element kind, not a connection kind",
        ),
        (
            "D7",
            "model/ports.toml:6 [P-AAAAAAAA].affected_by.nowhere",
            "connection kind 'nowhere' is unknown: no pack 'nowhere' is listed in `[packs]`",
        ),
        (
            "K5",
            "model/ports.toml:6 [P-AAAAAAAA].kinds",
            "'testkit.queue' is an element kind, not a connection kind",
        ),
        (
            "K5",
            "pernocta.toml.conventions.kinds.trigger",
            "'testkit.queue' is an element kind, not a connection kind",
        ),
    ]


def test_templates_name_kinds_of_the_right_sort(empty_project: Path) -> None:
    # Names in templates are checked like names in the model (ADR 0017 §1).
    _project(empty_project, 'testkit = "*"\n')
    templates = empty_project / "templates" / "serving"
    templates.mkdir(parents=True)
    (templates / "elements.toml").write_text(
        PREAMBLE + '\n[[element]]\nid = "E-AAAAAAAA"\nkinds = { must = ["testkit.wait"] }\n'
        'name = "server"\n',
        encoding="utf-8",
    )
    (templates / "ports.toml").write_text(
        PREAMBLE + '\n[[port]]\nid = "P-AAAAAAAA"\nelement = "E-AAAAAAAA"\nname = "m"\n'
        'direction = "consumes"\nkinds = { must = ["testkit.queue", "trigger"] }\n',
        encoding="utf-8",
    )
    assert _messages(_assemble(empty_project)) == [
        (
            "K5",
            "templates/serving/elements.toml:6 [E-AAAAAAAA].kinds",
            "'testkit.wait' is a connection kind, not an element kind",
        ),
        (
            "K5",
            "templates/serving/ports.toml:6 [P-AAAAAAAA].kinds",
            "'testkit.queue' is an element kind, not a connection kind",
        ),
    ]


def test_kind_cycles_through_includes(empty_project: Path) -> None:
    _project(
        empty_project,
        "",
        kinds='[[kind]]\nname = "custom.a"\napplies_to = [\n  "element",\n]\n'
        'includes = [\n  "custom.b",\n]\n\n'
        '[[kind]]\nname = "custom.b"\napplies_to = [\n  "element",\n]\n'
        'refines = [\n  "custom.a",\n]\n\n'
        '[[kind]]\nname = "custom.c"\napplies_to = [\n  "element",\n]\n'
        'includes = [\n  "custom.d",\n]\n\n'
        '[[kind]]\nname = "custom.d"\napplies_to = [\n  "element",\n]\n'
        'includes = [\n  "custom.c",\n]\n',
    )
    findings = [(f.code, f.message) for f in _assemble(empty_project).findings if f.code == "K4"]
    # a includes b, and b refines a, say the same thing twice: no cycle. c and d include
    # each other: a cycle.
    assert findings == [("K4", "kind cycle through custom.c, custom.d")]
