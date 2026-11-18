"""Pack code (slice 1 step 3g): loading, the registrar, guards, and `packapi.testing`."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from pernocta import format_version
from pernocta.model import Element
from pernocta.packapi import Answer, Domain, FinitePoset, KeyScheme, RangeDomain
from pernocta.packapi.testing import (
    check_domain,
    check_key_scheme,
    check_pack,
    domain_problems,
    pack_problems,
)
from pernocta.project import ProjectResult, load_project
from pernocta.registry.code import import_problems, load_code
from pernocta.store.packs import load_pack
from pernocta.types import TypeEngine, parse_type
from tests.support import REPO

FIXTURES = REPO / "tests" / "packs"
TESTKIT = FIXTURES / "testkit" / "0.1.0"
CODE = "code/testkit_code.py"


def _variant(packs: Path, version: str, **replacements: str) -> Path:
    """testkit installed as `version`, with text replaced in its files (`path=old→new`)."""
    target = packs / "testkit" / version
    shutil.copytree(TESTKIT, target)
    manifest = target / "pack.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace('version = "0.1.0"', f'version = "{version}"'),
        encoding="utf-8",
    )
    for key, change in replacements.items():
        old, new = change.split("→")
        path = target / key.replace("__", "/").replace("_py", ".py").replace("_toml", ".toml")
        text = path.read_text(encoding="utf-8")
        assert old in text, (path, old)
        path.write_text(text.replace(old, new), encoding="utf-8")
    return target


@pytest.fixture
def packs(tmp_path: Path) -> Path:
    root = tmp_path / "packs"
    root.mkdir()
    return root


def _project(pernocta_dir: Path, packs_toml: str) -> Path:
    (pernocta_dir / "pernocta.toml").write_text(
        f"{format_version.LINE}\n[packs]\n{packs_toml}", encoding="utf-8"
    )
    return pernocta_dir


def _k12(result: ProjectResult) -> list[str]:
    return [f.message for f in result.findings if f.code == "K12"]


def _leq(result: ProjectResult, a: str, b: str, owner: str = "custom") -> Any:
    engine = TypeEngine(result.registry)
    return engine.leq(parse_type(a, owner), parse_type(b, owner))


# ---- testkit's own code


def test_testkit_code_loads() -> None:
    code = load_code(load_pack(TESTKIT).pack)
    assert sorted(code.implementations) == [
        "testkit.int",
        "testkit.schema",
        "testkit.symbol",
        "testkit.version",
    ]
    assert [(f.code, f.severity, str(f.location)) for f in code.findings] == [
        ("K11", "info", "testkit/0.1.0/domains.toml:5 [testkit]")
    ]
    assert "the pack provides no implementation" in code.findings[0].message
    assert not list(TESTKIT.rglob("__pycache__"))  # nothing written into the pack


def test_packapi_testing_on_testkit() -> None:
    check_pack(TESTKIT)
    with pytest.raises(AssertionError, match="K11"):
        check_pack(TESTKIT, strict=True)
    code = load_code(load_pack(TESTKIT).pack)
    ints = code.implementations["testkit.int"]
    check_domain(ints, [ints.parse(t) for t in ("0..9", "5..20", "7", "..3", "10..", "0..1;5..9")])
    schemas = code.implementations["testkit.schema"]
    check_domain(schemas, [schemas.parse(t) for t in ("[a]", "[a,b]", "[c]", "[]")])
    module = load_code(load_pack(TESTKIT).pack)  # the cached registration
    assert module.implementations.keys() == code.implementations.keys()


def test_the_engine_decides_testkit_values(packs: Path, empty_project: Path) -> None:
    _variant(packs, "0.1.0")
    shutil.copytree(FIXTURES / "testkit_more", packs / "testkit_more")
    result = load_project(_project(empty_project, 'testkit = "*"\ntestkit_more = "*"\n'), packs)
    assert _leq(result, "testkit.int:3", "testkit.count").yes
    assert _leq(result, "testkit.int:70000", "testkit.count").no
    assert _leq(result, "testkit.int:0..1", "testkit.flag | testkit.int:5").yes
    # A type source read by pack code, relative to the pack that holds the reference:
    assert _leq(result, "testkit.record", "testkit.schema:[id,value,extra]").yes
    assert _leq(result, "testkit.record", "testkit.schema:[id]").no
    assert _leq(result, "testkit_more.payload", "testkit.schema:[name] | testkit.int:*").yes
    # Domain values implementing an abstract type (`Domain.implements`):
    assert _leq(result, "testkit.schema:[a]", "testkit.message").yes


def test_templates_are_found_by_reference(packs: Path, empty_project: Path) -> None:
    _variant(packs, "0.1.0")
    result = load_project(_project(empty_project, 'testkit = "*"\n'), packs)
    assert [f for f in result.findings if f.code in ("D7", "K5", "K6")] == []
    found = result.registry.template("testkit:E-TKC00001")
    assert found is not None
    context, record = found
    assert context.owner == "testkit"
    assert isinstance(record, Element) and record.name == "caller"
    assert context.model.template_name(record) == "call"
    assert result.registry.template("testkit:E-TKC99999") is None
    assert result.registry.template("absent:E-TKC00000") is None


def test_type_sources_stay_inside_their_owner(packs: Path, empty_project: Path) -> None:
    _variant(packs, "0.1.0")
    result = load_project(_project(empty_project, 'testkit = "*"\n'), packs)
    escape = "testkit.schema:@../../secret.json#/item"
    verdict = _leq(result, escape, "testkit.schema:[a]", owner="testkit")
    assert verdict.unknown_
    assert verdict.reasons == {"type source ../../secret.json leads outside its owner's directory"}


# ---- code that can't be used (K12)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            "import json→import socket",
            "testkit_code.py:5: imports socket, which packs may not use (networking, processes, "
            "native code or dynamic imports)",
        ),
        (
            "import json→import pernocta.store",
            "imports pernocta.store, which is pernocta's internals: packs use only "
            "pernocta.packapi",
        ),
        ("import json→import yaml", "imports yaml, which isn't in the standard library"),
        ("import json→import json(", "code/testkit_code.py: not valid Python"),
    ],
)
def test_import_policy(packs: Path, empty_project: Path, change: str, message: str) -> None:
    _variant(packs, "0.1.0", code__testkit_code_py=change)
    [problem] = _k12(load_project(_project(empty_project, 'testkit = "*"\n'), packs))
    assert problem.startswith("pack testkit's code is not loaded: ")
    assert message in problem


def test_relative_imports_and_packapi_are_allowed(tmp_path: Path) -> None:
    code = tmp_path / "code"
    code.mkdir()
    (code / "a.py").write_text(
        "from . import b\nfrom .b import c\nfrom pernocta.packapi import Domain\n"
        "import os.path\nfrom __future__ import annotations\n",
        encoding="utf-8",
    )
    assert import_problems(code) == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (
            {"pack_toml": 'api = "0.1.0"→api = "0.2.0"'},
            "pack testkit uses pack API 0.2.0; this pernocta implements only 0.1.0 (ADR 0035)",
        ),
        (
            {"pack_toml": "testkit_code:register→testkit_code:missing"},
            "pack testkit's code failed to load: AttributeError: testkit_code has no function "
            "missing",
        ),
        (
            {"pack_toml": "testkit_code:register→nowhere:register"},
            "pack testkit's code failed to load: ModuleNotFoundError",
        ),
        (
            {
                "code__testkit_code_py": "def register(pack: Registrar) -> None:\n→"
                "def register(pack: Registrar) -> None:\n    raise RuntimeError('boom')\n"
            },
            "pack testkit's testkit_code:register raised RuntimeError: boom",
        ),
    ],
)
def test_code_that_fails(
    packs: Path, empty_project: Path, changes: dict[str, str], message: str
) -> None:
    _variant(packs, "0.1.0", **changes)
    result = load_project(_project(empty_project, 'testkit = "*"\n'), packs)
    [problem] = _k12(result)
    assert problem.startswith(message)
    assert result.registry.implementations == {}  # its values stay unknown
    assert _leq(result, "testkit.int:3", "testkit.count").unknown_


def test_wrong_registrations_are_refused_one_by_one(packs: Path, empty_project: Path) -> None:
    _variant(
        packs,
        "0.1.0",
        code__testkit_code_py='    pack.set_domain("testkit.schema", Schemas())\n→'
        '    pack.set_domain("testkit.schema", Schemas())\n'
        '    pack.set_domain("testkit.other", Schemas())\n'
        '    pack.version_scheme("testkit.int", Dotted())\n'
        '    pack.set_domain("testkit.int", IntRanges())\n'
        '    pack.set_domain("testkit", Dotted())\n',
    )
    result = load_project(_project(empty_project, 'testkit = "*"\n'), packs)
    assert _k12(result) == [  # sorted by message, as findings at one location are
        "pack testkit's code registers 'testkit' as a set, which domains.toml doesn't declare",
        "pack testkit's code registers 'testkit.int' as a version_scheme, which domains.toml "
        "doesn't declare",
        "pack testkit's code registers 'testkit.int' twice",
        "pack testkit's code registers 'testkit.other', which domains.toml doesn't declare",
    ]
    assert sorted(result.registry.implementations) == [
        "testkit.int",
        "testkit.schema",
        "testkit.symbol",
        "testkit.version",
    ]


def test_pack_bugs_become_unknown_answers(packs: Path, empty_project: Path) -> None:
    _variant(
        packs,
        "0.1.0",
        code__testkit_code_py="return Answer.YES if self.meet(a, b) == a else Answer.NO→"
        "raise RuntimeError('boom')",
    )
    result = load_project(_project(empty_project, 'testkit = "*"\n'), packs)
    verdict = _leq(result, "testkit.int:3", "testkit.count")
    assert verdict.unknown_
    assert verdict.reasons == {"pack testkit raised RuntimeError in testkit.int.leq: boom"}


def test_two_versions_in_one_process(packs: Path, empty_project: Path, tmp_path: Path) -> None:
    _variant(packs, "0.1.0")
    _variant(
        packs,
        "0.2.0",
        code__testkit_code_py="return Answer.YES if self.meet(a, b) == a else Answer.NO→"
        "return Answer.UNKNOWN",
    )
    _project(empty_project, 'testkit = "<0.2.0"\n')
    assert _leq(load_project(empty_project, packs), "testkit.int:3", "testkit.count").yes
    _project(empty_project, 'testkit = ">=0.2.0"\n')
    assert _leq(load_project(empty_project, packs), "testkit.int:3", "testkit.count").unknown_


def test_data_only_packs_leave_capabilities_unimplemented(packs: Path, empty_project: Path) -> None:
    root = _variant(packs, "0.1.0")
    shutil.rmtree(root / "code")
    manifest = root / "pack.toml"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text[: text.index("\n[code]")] + "\n", encoding="utf-8")
    result = load_project(_project(empty_project, 'testkit = "*"\n'), packs)
    assert [f.message.split(",")[0] for f in result.findings if f.code == "K11"] == [
        "domain 'testkit' declares 'binding'",
        "domain 'testkit.int' declares 'set'",
        "domain 'testkit.schema' declares 'set'",
        "domain 'testkit.schema' declares 'type_source'",
        "domain 'testkit.symbol' declares 'set'",
        "domain 'testkit.version' declares 'version_scheme'",
    ]


# ---- packapi.testing catches broken domains


class Lopsided(Domain[frozenset[str]]):
    """Join forgets its second argument; leq claims too much."""

    id = "broken"

    def top(self) -> frozenset[str]:
        return frozenset({"a", "b"})

    def bottom(self) -> frozenset[str]:
        return frozenset()

    def meet(self, a: frozenset[str], b: frozenset[str]) -> frozenset[str]:
        return a & b

    def join(self, a: frozenset[str], b: frozenset[str]) -> frozenset[str]:
        return a

    def leq(self, a: frozenset[str], b: frozenset[str]) -> Answer:
        return Answer.YES

    def is_empty(self, a: frozenset[str]) -> Answer:
        return Answer.of(not a)

    def parse(self, text: str) -> frozenset[str]:
        return frozenset(text.split(",")) if text else frozenset()

    def render(self, value: frozenset[str]) -> str:
        return ",".join(sorted(value))


def test_broken_domains_are_caught() -> None:
    problems = domain_problems(Lopsided(), [frozenset({"a"}), frozenset({"b"})])
    assert "join(a, b) is commutative" in problems
    assert "a ⊑ b agrees with meet(a, b) being a" in problems
    with pytest.raises(AssertionError, match="domain 'broken'"):
        check_domain(Lopsided(), [frozenset({"a"})])


class Integers(KeyScheme[int]):
    def parse_key(self, text: str) -> int:
        return int(text)

    def render_key(self, key: int) -> str:
        return str(key)


def test_core_domains_obey_the_laws() -> None:
    ranges = RangeDomain("ints", Integers())
    check_domain(ranges, [ranges.parse(t) for t in (">=1 <5", "==3", ">=4", "<0 || >9")])
    check_key_scheme(Integers(), ["1", "2", "10"])
    poset = FinitePoset("kinds", {"a": [], "b": ["a"], "c": ["a"]})
    check_domain(poset, [poset.parse(t) for t in ("a", "b", "c", "b | c")])


def test_pack_problems_reports_load_errors(tmp_path: Path) -> None:
    broken = tmp_path / "broken" / "1.0.0"
    broken.mkdir(parents=True)
    (broken / "pack.toml").write_text(format_version.LINE + 'id = "broken"\n', encoding="utf-8")
    problems = pack_problems(broken)
    assert any("version: required field is missing" in p for p in problems)
