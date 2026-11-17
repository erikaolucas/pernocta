"""Loading packs (ADR 0014): manifests, namespaces, contents, icons and `[packs]`."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from pernocta import format_version
from pernocta.model import AttrDecl
from pernocta.store import LoadError, ModelStore
from pernocta.store.manifest import parse_manifest
from pernocta.store.packs import load_pack
from tests.support import REPO

TESTKIT = REPO / "tests" / "packs" / "testkit" / "0.1.0"
MANIFEST = (
    format_version.LINE + 'id = "{id}"\nversion = "{version}"\ntitle = "t"\nlicense = "MIT"\n'
)


@pytest.fixture
def testkit_copy(tmp_path: Path) -> Path:
    target = tmp_path / "packs" / "testkit" / "0.1.0"
    shutil.copytree(TESTKIT, target)
    return target


def _problems(action: object) -> list[str]:
    assert callable(action)
    with pytest.raises(LoadError) as raised:
        action()
    return [str(problem) for problem in raised.value.problems]


def test_testkit_loads_without_findings() -> None:
    result = load_pack(TESTKIT)
    assert result.findings == ()
    pack = result.pack
    assert (pack.manifest.id, pack.manifest.version, pack.manifest.has_code) == (
        "testkit",
        "0.1.0",
        True,
    )
    assert sorted(pack.kinds) == [
        "testkit.component",
        "testkit.interrupt",
        "testkit.queue",
        "testkit.wait",
    ]
    queue = pack.kinds["testkit.queue"]
    assert queue.icon == "icons/queue.svg"
    assert queue.attrs == {
        "capacity": AttrDecl("testkit.count", 16),
        "ordered": AttrDecl("testkit.flag"),
    }
    assert pack.domains["testkit.schema"].capabilities == {"set", "type_source"}
    # Its templates (ADR 0026 §2): a call, a feed and an import, each with two parts.
    assert pack.templates.templates() == ("call", "feed", "import")
    assert len(pack.templates.elements) == 6
    assert len(pack.templates.ports) == 8
    assert len(pack.templates.invariants) == 1
    assert str(pack.template_locations["element", "E-TKC00002"]) == (
        "testkit/0.1.0/templates/call/elements.toml:10 [E-TKC00002]"
    )
    assert str(pack.locations["kind", "testkit.queue"]) == (
        "testkit/0.1.0/kinds.toml:24 [testkit.queue]"
    )


def test_names_must_be_in_the_pack_namespace(testkit_copy: Path) -> None:
    kinds = testkit_copy / "kinds.toml"
    kinds.write_text(
        kinds.read_text(encoding="utf-8") + '\n[[kind]]\nname = "other.thing"\n',
        encoding="utf-8",
    )
    [problem] = _problems(lambda: load_pack(testkit_copy))
    assert problem.endswith(
        "[other.thing].name: 'other.thing' is outside the namespace of 'testkit': "
        "names defined here are 'testkit' or start with 'testkit.'"
    )


def _without_code_table(pack: Path) -> None:
    manifest = pack / "pack.toml"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text[: text.index("\n[code]")] + "\n", encoding="utf-8")


def test_packs_hold_only_vocabulary(testkit_copy: Path) -> None:
    (testkit_copy / "elements.toml").write_text("", encoding="utf-8")
    (testkit_copy / "views.toml").write_text("", encoding="utf-8")
    (testkit_copy / "protocols.toml").write_text("", encoding="utf-8")
    (testkit_copy / "notes.toml").write_text("", encoding="utf-8")
    (testkit_copy / "templates" / "call" / "views.toml").write_text("", encoding="utf-8")
    _without_code_table(testkit_copy)  # leaving code/ behind
    assert _problems(lambda: load_pack(testkit_copy)) == [
        "testkit/0.1.0/elements.toml: a pack holds element records only as templates, in "
        "templates/ (ADR 0017)",
        "testkit/0.1.0/notes.toml: unknown pack file",
        "testkit/0.1.0/protocols.toml: unknown pack file",
        "testkit/0.1.0/views.toml: packs don't hold view records (ADR 0014 §1)",
        "testkit/0.1.0/code: code without a [code] table in pack.toml: it would never be loaded",
        "testkit/0.1.0/templates/call/views.toml: unknown template file",
    ]


def test_template_elements_have_no_bindings(testkit_copy: Path) -> None:
    elements = testkit_copy / "templates" / "call" / "elements.toml"
    text = elements.read_text(encoding="utf-8").replace(
        'name = "callee"\n', 'name = "callee"\nbinds = [\n  "path:src/x.py",\n]\n'
    )
    elements.write_text(text, encoding="utf-8")
    assert _problems(lambda: load_pack(testkit_copy)) == [
        "testkit/0.1.0/templates/call/elements.toml:10 [E-TKC00002]: template elements don't bind "
        "to code (ADR 0017 §1)"
    ]


def test_code_table_needs_a_code_directory(testkit_copy: Path) -> None:
    shutil.rmtree(testkit_copy / "code")
    assert _problems(lambda: load_pack(testkit_copy)) == [
        "testkit/0.1.0/pack.toml.code: no code/ directory"
    ]
    _without_code_table(testkit_copy)
    assert not load_pack(testkit_copy).pack.manifest.has_code


def test_non_canonical_pack_files_are_reported_not_rewritten(testkit_copy: Path) -> None:
    domains = testkit_copy / "domains.toml"
    text = domains.read_text(encoding="utf-8").replace("# pernocta pack file.", "# edited.")
    domains.write_text(text, encoding="utf-8")
    [finding] = load_pack(testkit_copy).findings
    assert (finding.code, str(finding.location)) == ("S1", "testkit/0.1.0/domains.toml")
    assert domains.read_text(encoding="utf-8") == text


def test_manifest_problems() -> None:
    bad = (
        format_version.LINE + 'id = "Bad"\nversion = "1.0"\ntitle = "t"\nextra = 1\n'
        '[requires]\ncustom = "*"\n[code]\nentry = "not an entry"\n'
    )
    problems = _problems(lambda: parse_manifest(bad, Path("pack.toml")))
    assert problems == [
        "pack.toml.extra: unknown field",
        "pack.toml.id: expected a pack ID, got 'Bad'",
        "pack.toml.version: expected a semver version, got '1.0'",
        "pack.toml.license: required field is missing",
        "pack.toml.code: entry: expected `<module>:<function>`, got 'not an entry'; api: "
        "required field is missing",
        "pack.toml.requires.custom: 'custom' is reserved and can't be a pack ID",
    ]
    # A manifest of another format version is not read at all (ADR 0035).
    other = bad.replace(format_version.VERSION, "0.16.0")
    assert _problems(lambda: parse_manifest(other, Path("pack.toml"))) == [
        "pack.toml.format: format 0.16.0: this pernocta reads only format 0.17.0 (ADR 0035)"
    ]


@pytest.mark.parametrize("reserved", ["custom", "path", "unit", "any", "unmodelled"])
def test_reserved_pack_ids(reserved: str) -> None:
    text = MANIFEST.format(id=reserved, version="1.0.0")
    [problem] = _problems(lambda: parse_manifest(text, Path("pack.toml")))
    assert problem == f"pack.toml.id: {reserved!r} is reserved and can't be a pack ID"


def test_semver_versions() -> None:
    for version in ("0.1.0", "1.2.3-rc.1", "1.2.3+build.5", "10.20.30-alpha.beta+exp"):
        assert parse_manifest(MANIFEST.format(id="p", version=version), Path("m")).version
    for version in ("1.2", "01.2.3", "1.2.3-", "v1.2.3"):
        _problems(lambda v=version: parse_manifest(MANIFEST.format(id="p", version=v), Path("m")))


def test_icons_are_checked(testkit_copy: Path) -> None:
    (testkit_copy / "icons" / "component.svg").unlink()
    (testkit_copy / "icons" / "queue.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><script>x</script></svg>', encoding="utf-8"
    )
    findings = [(f.code, str(f.location), f.message) for f in load_pack(testkit_copy).findings]
    assert findings == [
        (
            "D7",
            "testkit/0.1.0/kinds.toml:5 [testkit.component].icon",
            "icon file icons/component.svg does not exist",
        ),
        (
            "K1",
            "testkit/0.1.0/kinds.toml:24 [testkit.queue].icon",
            "icon is not a graphics-only SVG, so it is not used: element <script> is not allowed",
        ),
    ]


def test_icons_may_not_lead_outside_their_owner(testkit_copy: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside.svg"
    shutil.copy(testkit_copy / "icons" / "component.svg", outside)
    (testkit_copy / "icons" / "component.svg").unlink()
    (testkit_copy / "icons" / "component.svg").symlink_to(outside)
    [finding] = load_pack(testkit_copy).findings
    assert finding.code == "K1"
    assert "icons/component.svg leads outside its owner's directory" in finding.message


def _write_model(project: Path, name: str, body: str) -> None:
    (project / "model").mkdir(exist_ok=True)
    (project / "model" / name).write_text(body, encoding="utf-8")


def test_project_kinds_may_have_icons(empty_project: Path) -> None:
    _write_model(
        empty_project,
        "kinds.toml",
        format_version.LINE
        + '\n[[kind]]\nname = "custom.thing"\nicon = "pernocta/icons/thing.svg"\n',
    )
    codes = [f.code for f in ModelStore(empty_project).load().findings]
    assert "D7" in codes
    (empty_project / "icons").mkdir()
    shutil.copy(TESTKIT / "icons" / "component.svg", empty_project / "icons" / "thing.svg")
    codes = [f.code for f in ModelStore(empty_project).load().findings]
    assert codes == ["S1"]  # the file lacks the header; the icon is fine


def test_domains_belong_in_packs(empty_project: Path) -> None:
    _write_model(
        empty_project,
        "domains.toml",
        '[[domain]]\nname = "custom.d"\ncapabilities = [\n  "set",\n]\n',
    )
    assert _problems(lambda: ModelStore(empty_project).load()) == [
        "model/domains.toml: domain records belong in packs (ADR 0014)"
    ]


def test_domains_declare_a_capability(testkit_copy: Path) -> None:
    domains = testkit_copy / "domains.toml"
    domains.write_text(
        domains.read_text(encoding="utf-8")
        + '\n[[domain]]\nname = "testkit.empty"\ncapabilities = []\n',
        encoding="utf-8",
    )
    [problem] = _problems(lambda: load_pack(testkit_copy))
    assert problem.endswith("[testkit.empty]: a domain declares at least one capability")


def _config(project: Path, text: str) -> None:
    (project / "pernocta.toml").write_text(format_version.LINE + text, encoding="utf-8")


def test_packs_in_pernocta_toml(empty_project: Path) -> None:
    _config(
        empty_project,
        '[packs]\ntestkit = ">=0.1.0 <1.0.0"\nother = "*"\n\n[pack.testkit]\nlevel = 2\n',
    )
    config = ModelStore(empty_project).load().config
    assert config.packs == {"testkit": ">=0.1.0 <1.0.0", "other": "*"}
    assert config.pack_config == {"testkit": {"level": 2}}


def test_bad_pack_configuration(empty_project: Path) -> None:
    _config(
        empty_project,
        '[packs]\ncustom = "*"\nfine = 3\n\n[pack.missing]\na = 1\n',
    )
    assert _problems(lambda: ModelStore(empty_project).load()) == [
        "pernocta.toml: `packs`: 'custom' is reserved and can't be a pack ID",
        "pernocta.toml: `packs.fine` must be a version range string",
        "pernocta.toml: `[pack.missing]` configures a pack not in `[packs]`",
    ]


def test_spec_pack_excerpts_are_verbatim_from_testkit() -> None:
    spec = (REPO / "docs" / "spec" / "record-format.md").read_text(encoding="utf-8")
    kinds = spec[spec.index("### 3.6 `kind`") : spec.index("### 3.7 `type`")]
    manifest = spec[spec.index("### 9.2 `pack.toml`") : spec.index("### 9.3 Icons")]
    for section, file in ((kinds, "kinds.toml"), (manifest, "pack.toml")):
        [excerpt] = re.findall(r"```toml\n(.*?)```", section, flags=re.DOTALL)
        assert excerpt in (TESTKIT / file).read_text(encoding="utf-8"), file
