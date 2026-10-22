"""The registry (slice 1 step 3e): assembly, hierarchies, and how names are used."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from conftest import EXAMPLE, REPO

from pernocta.registry import RegistryResult, assemble
from pernocta.sets.logic import Answer
from pernocta.store import Finding, LoadError, ModelStore
from pernocta.store.files import HEADER
from pernocta.store.packs import Pack, load_pack
from pernocta.types import TypeEngine, parse_type
from pernocta.types.ast import DomainRef, Union

PACKS = REPO / "tests" / "packs"
TESTKIT = load_pack(PACKS / "testkit" / "0.1.0").pack
MORE = load_pack(PACKS / "testkit_more" / "0.1.0").pack


def _project(project: Path, packs: str, **files: str) -> None:
    (project / "pernocta.toml").write_text(f"format = 1\n\n[packs]\n{packs}", encoding="utf-8")
    model = project / "model"
    model.mkdir(exist_ok=True)
    for stem, body in files.items():
        (model / f"{stem}.toml").write_text(HEADER + "\n" + body, encoding="utf-8")


def _assemble(project: Path, *packs: Pack) -> RegistryResult:
    return assemble(ModelStore(project).load(), packs)


def _relevant(result: RegistryResult) -> list[Finding]:
    """Everything but K13: most tests list packs without using all of them."""
    return [f for f in result.findings if f.code != "K13"]


def _findings(result: RegistryResult) -> list[tuple[str, str, str]]:
    return [(f.code, str(f.location), f.message) for f in _relevant(result)]


GOOD = {
    "kinds": '[[kind]]\nname = "custom.special"\nrefines = [\n  "testkit_more.worker",\n]\n',
    "elements": '[[element]]\nid = "E-AAAAAAAA"\n'
    'kinds = { exact = ["custom.special"] }\nname = "a"\n'
    'version = { exact = "testkit.version:1.2" }\nbinds = [\n  "testkit:a.b",\n]\n',
    "ports": '[[port]]\nid = "P-AAAAAAAA"\nelement = "E-AAAAAAAA"\nname = "jobs"\n'
    'direction = "consumes"\nprotocol = { exact = "testkit_more.job@1" }\n'
    'type = { may = "testkit_more.job | testkit.record" }\n',
}
BOTH = 'testkit = "*"\ntestkit_more = "*"\n'


def test_assembles_the_core_packs_and_project(empty_project: Path) -> None:
    _project(empty_project, BOTH, **GOOD)
    result = _assemble(empty_project, TESTKIT, MORE)
    assert result.findings == ()
    registry = result.registry
    assert list(registry.kinds) == [
        "custom.special",
        "testkit.component",
        "testkit.interrupt",
        "testkit.queue",
        "testkit.wait",
        "testkit_more.worker",
    ]
    origin = registry.kinds["testkit_more.worker"].origin
    assert (origin.owner, origin.version, str(origin.location)) == (
        "testkit_more",
        "0.1.0",
        "testkit_more/0.1.0/kinds.toml:3 [testkit_more.worker]",
    )
    assert registry.kinds["custom.special"].origin.owner == "custom"
    assert sorted(registry.domains) == [
        "testkit",
        "testkit.int",
        "testkit.schema",
        "testkit.symbol",
        "testkit.version",
    ]


def test_order_of_packs_does_not_matter(empty_project: Path) -> None:
    _project(empty_project, BOTH, **GOOD)
    assert _assemble(empty_project, TESTKIT, MORE) == _assemble(empty_project, MORE, TESTKIT)


def test_hierarchies(empty_project: Path) -> None:
    _project(empty_project, BOTH + 'absent = "*"\n', **GOOD)
    registry = _assemble(empty_project, TESTKIT, MORE).registry
    assert registry.is_kind("custom.special", "testkit.component").yes
    assert registry.is_kind("testkit.queue", "testkit_more.worker").no
    assert registry.is_kind("absent.thing", "unit").yes  # every kind is a unit
    unknown = registry.is_kind("absent.thing", "testkit.component")
    assert unknown.answer is Answer.UNKNOWN
    assert unknown.reasons == {"element kind 'absent.thing' is not known"}
    assert registry.is_protocol("testkit_more.job@1", "testkit.call@1").yes
    assert registry.is_protocol("testkit.call@1", "testkit_more.job@1").no
    assert registry.is_protocol("testkit_more.job@>=1", "testkit.call@1").yes


def test_the_registry_is_the_type_environment(empty_project: Path) -> None:
    _project(empty_project, BOTH, **GOOD)
    registry = _assemble(empty_project, TESTKIT, MORE).registry
    engine = TypeEngine(registry)
    assert engine.leq(parse_type("testkit_more.job"), parse_type("testkit.message")).yes
    assert engine.leq(parse_type("testkit.response"), parse_type("testkit.request")).no
    # Domain values wait for pack code (step 3g): unknown, never an error.
    values = engine.leq(parse_type("testkit.int:1"), parse_type("testkit.count"))
    assert values.reasons == {"no pack provides domain 'testkit.int'"}
    # A pack's type-source paths belong to the pack.
    payload = registry.named("testkit_more.payload")
    assert payload is not None and isinstance(payload.definition, Union)
    [reference] = [m for m in payload.definition.members if isinstance(m, DomainRef)]
    assert reference.owner == "testkit_more"
    assert registry.root_of("testkit_more") == MORE.root
    assert registry.root_of("custom") == empty_project.parent
    with pytest.raises(LookupError):
        registry.root_of("nobody")


def test_unavailable_packs_are_errors_once(empty_project: Path) -> None:
    _project(
        empty_project,
        'absent = "*"\ntestkit_more = "*"\n',
        kinds='[[kind]]\nname = "custom.k"\nrefines = [\n  "absent.thing",\n]\n',
    )
    # testkit_more requires testkit, which isn't given either.
    assert _findings(_assemble(empty_project, MORE)) == [
        (
            "K2",
            "pernocta.toml.packs.absent",
            "pack 'absent' is listed but not available; everything it provides is unknown",
        ),
        (
            "K2",
            "testkit_more/0.1.0/pack.toml.requires.testkit",
            "pack 'testkit_more' requires 'testkit', which is not available; everything it "
            "provides is unknown",
        ),
    ]


def test_unknown_names(empty_project: Path) -> None:
    _project(
        empty_project,
        'testkit = "*"\n',
        kinds='[[kind]]\nname = "custom.a"\nrefines = [\n  "nobody.thing",\n]\n\n'
        '[[kind]]\nname = "custom.b"\nrefines = [\n  "testkit.missing",\n]\n\n'
        '[[kind]]\nname = "custom.c"\nrefines = [\n  "custom.missing",\n]\n\n'
        '[[kind]]\nname = "custom.d"\nrefines = [\n  "unit.special",\n]\n',
    )
    assert [m for _, _, m in _findings(_assemble(empty_project, TESTKIT))] == [
        "kind 'nobody.thing' is unknown: no pack 'nobody' is listed in `[packs]`",
        "pack testkit 0.1.0 defines no kind 'testkit.missing'",
        "no kind 'custom.missing' is defined in this project",
        "the core defines no kind 'unit.special'",
    ]


def test_names_from_undeclared_packs(empty_project: Path, tmp_path: Path) -> None:
    # Only testkit_more is listed; testkit is there only as its dependency.
    _project(
        empty_project,
        'testkit_more = "*"\n',
        kinds='[[kind]]\nname = "custom.k"\nrefines = [\n  "testkit.component",\n]\n',
    )
    [(code, where, message)] = _findings(_assemble(empty_project, TESTKIT, MORE))
    assert (code, where) == ("K3", "model/kinds.toml:4 [custom.k].refines")
    assert message == (
        "'testkit.component' comes from pack 'testkit', which `[packs]` doesn't list: it is "
        "here only as another pack's dependency"
    )
    [finding] = _relevant(_assemble(empty_project, TESTKIT, MORE))
    assert finding.severity == "error"
    # A pack that forgets a `requires` is a warning: the project can't fix it.
    loose = tmp_path / "packs" / "loose" / "1.0.0"
    loose.mkdir(parents=True)
    (loose / "pack.toml").write_text(
        'format = 1\nid = "loose"\nversion = "1.0.0"\ntitle = "l"\nlicense = "MIT"\n',
        encoding="utf-8",
    )
    (loose / "kinds.toml").write_text(
        '[[kind]]\nname = "loose.k"\nrefines = [\n  "testkit.component",\n]\n', encoding="utf-8"
    )
    _project(empty_project, 'loose = "*"\ntestkit = "*"\n')
    [finding] = _relevant(_assemble(empty_project, TESTKIT, load_pack(loose).pack))
    assert (finding.code, finding.severity, str(finding.location)) == (
        "K3",
        "warning",
        "loose/1.0.0/kinds.toml:1 [loose.k].refines",
    )


def test_cycles(empty_project: Path) -> None:
    _project(
        empty_project,
        "",
        kinds='[[kind]]\nname = "custom.a"\nrefines = [\n  "custom.b",\n]\n\n'
        '[[kind]]\nname = "custom.b"\nrefines = [\n  "custom.a",\n]\n',
        types='[[type]]\nname = "custom.t"\ndefinition = "custom.u | custom.v"\n\n'
        '[[type]]\nname = "custom.u"\ndefinition = "custom.t*"\n\n'
        '[[type]]\nname = "custom.v"\nrefines = [\n  "any",\n]\n',
    )
    assert _findings(_assemble(empty_project)) == [
        ("K4", "model/kinds.toml:4 [custom.a].refines", "kind cycle through custom.a, custom.b"),
        ("K4", "model/types.toml:4 [custom.t]", "type cycle through custom.t, custom.u"),
    ]


def test_wrong_categories_and_capabilities(empty_project: Path) -> None:
    _project(
        empty_project,
        'testkit = "*"\n',
        kinds='[[kind]]\nname = "custom.k"\nrefines = [\n  "testkit.int",\n]\n',
        types='[[type]]\nname = "custom.t"\ndefinition = "testkit.int:@x.json#/y"\n',
        elements='[[element]]\nid = "E-AAAAAAAA"\n'
        'kinds = { exact = ["testkit.count"] }\nname = "a"\n'
        'version = { exact = "testkit.int:1" }\nbinds = [\n  "testkit.int:x",\n]\n',
        ports='[[port]]\nid = "P-AAAAAAAA"\nelement = "E-AAAAAAAA"\nname = "p"\n'
        'direction = "produces"\ntype = { exact = "testkit:a" }\n',
    )
    assert _findings(_assemble(empty_project, TESTKIT)) == [
        (
            "K6",
            "model/elements.toml:4 [E-AAAAAAAA].binds",
            "domain 'testkit.int' doesn't declare the 'binding' capability needed for bindings",
        ),
        (
            "K5",
            "model/elements.toml:4 [E-AAAAAAAA].kinds",
            "'testkit.count' is a type, not an element kind",
        ),
        (
            "K6",
            "model/elements.toml:4 [E-AAAAAAAA].version",
            "domain 'testkit.int' doesn't declare the 'version_scheme' capability needed for "
            "versions",
        ),
        (
            "K5",
            "model/kinds.toml:4 [custom.k].refines",
            "'testkit.int' is a domain, not a kind",
        ),
        (
            "K6",
            "model/ports.toml:4 [P-AAAAAAAA].type",
            "domain 'testkit' doesn't declare the 'set' capability needed for values in types",
        ),
        (
            "K6",
            "model/types.toml:4 [custom.t].definition",
            "domain 'testkit.int' doesn't declare the 'type_source' capability needed for type "
            "references",
        ),
    ]


def test_the_example_needs_only_its_packs() -> None:
    project = ModelStore(EXAMPLE).load()
    result = assemble(project, [])
    assert {(f.code, str(f.location)) for f in result.findings} == {
        ("K2", f"pernocta.toml.packs.{pack}") for pack in project.config.packs
    } | {("K13", "pernocta.toml.packs.git"), ("K13", "pernocta.toml.packs.mermaid")}
    assert result.registry.is_kind("custom.repository", "c4.component").yes
    assert result.registry.is_kind("custom.repository", "sql.database").unknown_


def test_bounds_and_types_are_checked_when_loading(empty_project: Path) -> None:
    _project(
        empty_project,
        "",
        elements='[[element]]\nid = "E-AAAAAAAA"\nname = "a"\nversion = { exact = "1.0" }\n',
        ports='[[port]]\nid = "P-AAAAAAAA"\nelement = "E-AAAAAAAA"\nname = "p"\n'
        'direction = "produces"\nprotocol = { exact = "Not A Name" }\ntype = { may = "a |" }\n',
    )
    with pytest.raises(LoadError) as raised:
        ModelStore(empty_project).load()
    messages = [problem.message for problem in raised.value.problems]
    assert messages[0] == "expected a version value `<scheme>:<range>`, got '1.0'"
    assert messages[1] == "expected a registry name, optionally with @version, got 'Not A Name'"
    assert messages[2].startswith("not a type expression:")


def test_a_pack_can_be_copied_and_still_resolve(tmp_path: Path, empty_project: Path) -> None:
    copy = tmp_path / "elsewhere" / "testkit" / "0.1.0"
    shutil.copytree(TESTKIT.root, copy)
    _project(empty_project, 'testkit = "*"\n')
    registry = _assemble(empty_project, load_pack(copy).pack).registry
    assert registry.root_of("testkit") == copy


def test_languages_come_from_packs(empty_project: Path) -> None:
    element = '[[element]]\nid = "E-{n}AAAAAAA"\nname = "{name}"\nlanguage = "{language}"\n'
    _project(
        empty_project,
        'testkit = "*"\n',
        elements="\n".join(
            element.format(n=n, name=name, language=language)
            for n, name, language in (
                ("A", "fine", "testkit"),  # a domain with the binding capability
                ("B", "not_a_language", "testkit.int"),
                ("C", "unknown", "cobol"),
            )
        ),
    )
    assert [
        (where, message) for _, where, message in _findings(_assemble(empty_project, TESTKIT))
    ] == [
        (
            "model/elements.toml:9 [E-BAAAAAAA].language",
            "domain 'testkit.int' doesn't declare the 'binding' capability needed for an "
            "element's language",
        ),
        (
            "model/elements.toml:14 [E-CAAAAAAA].language",
            "domain 'cobol' is unknown: no pack 'cobol' is listed in `[packs]`",
        ),
    ]


def test_listed_packs_that_nothing_uses(empty_project: Path) -> None:
    _project(
        empty_project,
        BOTH + 'absent = "*"\n',
        protocols='[[protocol]]\nname = "custom.p@1"\nover = "testkit.call@1"\nroles = [\n'
        '  "a",\n]\nmessages = [\n  "m",\n]\n'
        'message.m = { from = "a", to = "a", type = "nothing" }\n',
    )
    unused = [
        (f.severity, str(f.location), f.message)
        for f in _assemble(empty_project, TESTKIT, MORE).findings
        if f.code == "K13"
    ]
    # testkit is used by the project's own protocol; testkit_more and absent by nothing.
    assert unused == [
        (
            "info",
            "pernocta.toml.packs.absent",
            "pack 'absent' is listed, but nothing in this project uses its names",
        ),
        (
            "info",
            "pernocta.toml.packs.testkit_more",
            "pack 'testkit_more' is listed, but nothing in this project uses its names",
        ),
    ]
