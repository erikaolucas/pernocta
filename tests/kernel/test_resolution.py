"""Packs directory, resolution and the lock (slice 1 step 3f), through `load_project`."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from pernocta import format_version
from pernocta.project import ProjectResult, load_project, lock_packs
from pernocta.registry.directory import ENVIRONMENT, default_packs_dir, scan
from pernocta.registry.lock import LOCK, tree_hash
from pernocta.store import Finding, LoadError
from tests.support import EXAMPLE, PREAMBLE, REPO

FIXTURES = REPO / "tests" / "packs"


def install(
    packs: Path, pack_id: str, version: str, requires: dict[str, str] | None = None
) -> Path:
    """Install a copy of a fixture pack as `pack_id` `version`, with its own `requires`."""
    target = packs / pack_id / version
    shutil.copytree(FIXTURES / pack_id / "0.1.0", target)
    manifest = target / "pack.toml"
    text = manifest.read_text(encoding="utf-8").split("\n[requires]")[0]
    text = text.replace('version = "0.1.0"', f'version = "{version}"').rstrip("\n") + "\n"
    if requires:
        text += "\n[requires]\n" + "".join(f'{p} = "{r}"\n' for p, r in requires.items())
    manifest.write_text(text, encoding="utf-8")
    return target


@pytest.fixture
def packs(tmp_path: Path) -> Path:
    root = tmp_path / "packs"
    root.mkdir()
    return root


def project(pernocta_dir: Path, packs_toml: str, kinds: str = "") -> Path:
    (pernocta_dir / "pernocta.toml").write_text(
        f"{format_version.LINE}\n[packs]\n{packs_toml}", encoding="utf-8"
    )
    if kinds:
        (pernocta_dir / "model").mkdir(exist_ok=True)
        (pernocta_dir / "model" / "kinds.toml").write_text(
            PREAMBLE + "\n" + kinds, encoding="utf-8"
        )
    return pernocta_dir


def chosen(result: ProjectResult) -> dict[str, str]:
    return {pack.manifest.id: pack.manifest.version for pack in result.packs}


def findings(result: ProjectResult) -> list[Finding]:
    """Everything but K11 and K13: testkit's binding domain has no implementation before
    slice 2, and these projects list packs without using their names."""
    return [f for f in result.findings if f.code not in ("K11", "K13")]


def codes(result: ProjectResult) -> list[tuple[str, str]]:
    return [(f.code, str(f.location)) for f in findings(result)]


# ---- the directory


def test_packs_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(ENVIRONMENT, str(tmp_path))
    assert default_packs_dir() == tmp_path
    monkeypatch.delenv(ENVIRONMENT)
    assert default_packs_dir().parts[-2:] == ("pernocta", "packs")


def test_unusable_directories_are_reported_only_when_relevant(
    packs: Path, empty_project: Path
) -> None:
    install(packs, "testkit", "0.1.0")
    shutil.copytree(FIXTURES / "testkit" / "0.1.0", packs / "testkit" / "0.9.0")  # says 0.1.0
    (packs / "testkit" / "latest").mkdir()
    install(packs, "testkit", "1.0.0+a")
    install(packs, "testkit", "1.0.0+b")
    (packs / "other" / "1.0.0").mkdir(parents=True)  # no manifest, but nobody needs it
    index = scan(packs)
    assert [p.manifest.version for p in index.versions("testkit")] == ["0.1.0"]
    result = load_project(project(empty_project, 'testkit = "*"\n'), packs)
    messages = {str(f.location): f.message for f in result.findings if f.code == "K7"}
    assert messages == {
        "testkit/0.9.0": "not used: its manifest says testkit 0.1.0, but it is installed as "
        "testkit/0.9.0",
        "testkit/1.0.0+a": "not used: several builds of one version: 1.0.0+a, 1.0.0+b",
        "testkit/1.0.0+b": "not used: several builds of one version: 1.0.0+a, 1.0.0+b",
        "testkit/latest": "not used: 'latest' is not a semver version",
    }
    assert chosen(result) == {"testkit": "0.1.0"}


# ---- resolution


def test_newest_fitting_version_and_no_pre_releases(packs: Path, empty_project: Path) -> None:
    for version in ("0.1.0", "0.2.0", "0.3.0-rc.1", "1.0.0"):
        install(packs, "testkit", version)
    result = load_project(project(empty_project, 'testkit = ">=0.1.0 <1.0.0"\n'), packs)
    assert chosen(result) == {"testkit": "0.2.0"}
    assert codes(result) == [("K9", "pernocta.toml.packs")]  # no lock yet


def test_dependencies_constrain_and_backtrack(packs: Path, empty_project: Path) -> None:
    for version in ("0.1.0", "1.0.0"):
        install(packs, "testkit", version)
    install(packs, "testkit_more", "0.1.0", {"testkit": "<1.0.0"})
    install(packs, "testkit_more", "0.2.0", {"testkit": ">=1.0.0"})
    # The newest testkit_more needs testkit 1.x, which the project rules out: back off.
    listed = 'testkit = "<1.0.0"\ntestkit_more = "*"\n'
    result = load_project(project(empty_project, listed), packs)
    assert chosen(result) == {"testkit": "0.1.0", "testkit_more": "0.1.0"}
    assert [code for code, _ in codes(result)] == ["K9"]


def test_impossible_ranges(packs: Path, empty_project: Path) -> None:
    install(packs, "testkit", "1.0.0")
    install(packs, "testkit_more", "0.1.0", {"testkit": "<1.0.0"})
    listed = 'testkit = ">=1.0.0"\ntestkit_more = "*"\n'
    result = load_project(project(empty_project, listed), packs)
    [conflict] = [f for f in result.findings if f.code == "K8"]
    assert conflict.message == (
        "no installed version of 'testkit' satisfies every range (>=1.0.0 from `[packs]`; "
        "<1.0.0 from pack testkit_more 0.1.0); installed: 1.0.0. Everything it provides is "
        "unknown"
    )
    assert chosen(result) == {"testkit_more": "0.1.0"}
    assert [f.code for f in result.findings if f.code == "K2"] == []  # explained by K8


def test_packs_that_are_not_installed(packs: Path, empty_project: Path) -> None:
    install(packs, "testkit", "0.1.0")
    result = load_project(
        project(
            empty_project,
            'absent = "*"\ntestkit = "*"\n',
            '[[kind]]\nname = "custom.k"\nrefines = [\n  "testkit_more.worker",\n]\n',
        ),
        packs,
    )
    assert [(f.code, f.message) for f in findings(result) if f.code in ("K2", "D7")] == [
        (
            "D7",
            "kind 'testkit_more.worker' is unknown: no pack 'testkit_more' is listed in `[packs]`",
        ),
        ("K2", "pack 'absent' is listed but not available; everything it provides is unknown"),
    ]
    install(packs, "testkit_more", "0.1.0")
    result = load_project(empty_project, packs)
    [hint] = [f.message for f in result.findings if f.code == "D7"]
    assert hint == (
        "kind 'testkit_more.worker' is unknown: pack 'testkit_more' is installed but not listed "
        "in `[packs]`"
    )


# ---- the lock


def test_lock_pins_versions(packs: Path, empty_project: Path) -> None:
    install(packs, "testkit", "0.1.0")
    install(packs, "testkit_more", "0.1.0", {"testkit": "*"})
    project(empty_project, 'testkit_more = "*"\n')
    first = lock_packs(empty_project, packs)
    assert first.changed and first.findings == ()
    text = (empty_project / LOCK).read_text(encoding="utf-8")
    assert text == (
        "# pernocta pack lock. Written by pernocta; do not edit by hand (ADR 0014).\n\n"
        f"{format_version.LINE}\n"
        f'[[pack]]\nid = "testkit"\nversion = "0.1.0"\nhash = "{first.locked[0].hash}"\n\n'
        f'[[pack]]\nid = "testkit_more"\nversion = "0.1.0"\nhash = "{first.locked[1].hash}"\n'
    )
    assert not lock_packs(empty_project, packs).changed
    install(packs, "testkit", "0.2.0")  # newer, but the lock holds
    result = load_project(empty_project, packs)
    assert chosen(result) == {"testkit": "0.1.0", "testkit_more": "0.1.0"}
    assert findings(result) == []
    assert lock_packs(empty_project, packs).changed  # refreshing moves to 0.2.0
    assert chosen(load_project(empty_project, packs))["testkit"] == "0.2.0"


def test_out_of_date_lock_is_not_used(packs: Path, empty_project: Path) -> None:
    for version in ("0.1.0", "0.2.0"):
        install(packs, "testkit", version)
    install(packs, "testkit_more", "0.1.0")
    project(empty_project, 'testkit = "<0.2.0"\n')
    lock_packs(empty_project, packs)
    project(empty_project, 'testkit = ">=0.2.0"\ntestkit_more = "*"\n')
    result = load_project(empty_project, packs)
    [stale] = [f.message for f in result.findings if f.code == "K9"]
    assert stale == (
        "packs.lock is out of date (locked testkit 0.1.0 is outside >=0.2.0 from `[packs]`; "
        "testkit_more is needed but not locked), so the newest installed versions that fit "
        "are used"
    )
    assert chosen(result) == {"testkit": "0.2.0", "testkit_more": "0.1.0"}
    project(empty_project, "")
    [stale] = [f.message for f in findings(load_project(empty_project, packs))]
    assert "testkit is locked but nothing needs it" in stale


def test_locked_packs_must_be_installed_and_unchanged(packs: Path, empty_project: Path) -> None:
    root = install(packs, "testkit", "0.1.0")
    install(packs, "testkit_more", "0.1.0")
    project(empty_project, 'testkit = "*"\ntestkit_more = "*"\n')
    lock_packs(empty_project, packs)
    shutil.rmtree(packs / "testkit_more")
    (root / "types" / "record.json").write_text("{}\n", encoding="utf-8")
    result = load_project(empty_project, packs)
    assert [(f.code, str(f.location), f.message) for f in findings(result)] == [
        (
            "K10",
            "packs.lock [testkit]",
            "installed pack testkit 0.1.0 differs from the one locked (content hash), so results "
            "may differ from the lock's",
        ),
        (
            "K10",
            "packs.lock [testkit_more]",
            "locked pack testkit_more 0.1.0 is not installed; everything it provides is unknown",
        ),
    ]
    assert chosen(result) == {"testkit": "0.1.0"}  # used, despite the changed content


def test_hash_ignores_byte_code(packs: Path) -> None:
    root = install(packs, "testkit", "0.1.0")
    before = tree_hash(root)
    (root / "code" / "__pycache__").mkdir(parents=True)
    (root / "code" / "__pycache__" / "m.cpython-313.pyc").write_bytes(b"\0")
    assert tree_hash(root) == before
    (root / "code" / "m.py").write_text("", encoding="utf-8")
    assert tree_hash(root) != before


def test_bad_and_non_canonical_locks(packs: Path, empty_project: Path) -> None:
    install(packs, "testkit", "0.1.0")
    project(empty_project, 'testkit = "*"\n')
    lock_packs(empty_project, packs)
    lock = empty_project / LOCK
    lock.write_text(lock.read_text(encoding="utf-8").replace("# pernocta", "# edited"))
    assert codes(load_project(empty_project, packs)) == [("S1", "packs.lock")]
    lock.write_text(
        format_version.LINE + '<<<<<<< ours\n[[pack]]\nid = "testkit"\n', encoding="utf-8"
    )
    with pytest.raises(LoadError):
        load_project(empty_project, packs)


def test_no_packs_need_no_lock(packs: Path, empty_project: Path) -> None:
    assert load_project(empty_project, packs).findings == ()


def test_the_example_project(packs: Path) -> None:
    result = load_project(EXAMPLE, packs)
    listed = result.project.config.packs
    assert [c for c in codes(result) if c[0].startswith("K")] == [("K9", "pernocta.toml.packs")] + [
        ("K2", f"pernocta.toml.packs.{pack}") for pack in sorted(listed)
    ]
    # Its instances follow their templates. What its packs would say about types is
    # unknown, so types and flows are possible mismatches (G6, G9), never errors.
    graded = {code for code, _ in codes(result) if not code.startswith("K")}
    assert graded == {"G6", "G9"}
    assert all(f.severity != "error" for f in result.findings if f.code in graded)


def test_a_chosen_pack_that_fails_to_load(packs: Path, empty_project: Path) -> None:
    root = install(packs, "testkit", "0.1.0")
    (root / "kinds.toml").write_text(PREAMBLE + '\n[[kind]]\nname = "other.k"\n')
    result = load_project(project(empty_project, 'testkit = "*"\n'), packs)
    [failure] = [f for f in result.findings if f.code == "K7"]
    assert failure.severity == "error"
    assert str(failure.location) == "testkit/0.1.0"
    assert failure.message.startswith(
        "pack testkit 0.1.0 can't be loaded, so everything it provides is unknown: "
    )
    assert "outside the namespace of 'testkit'" in failure.message
    assert [f.code for f in result.findings if f.code == "K2"] == []  # explained by K7
    assert result.packs == ()
