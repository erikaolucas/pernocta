"""Findings (record-format §6): the model loads, and problems are reported."""

from __future__ import annotations

from pathlib import Path

from pernocta.store import ModelStore, Severity
from pernocta.store.files import HEADER


def _write(project: Path, name: str, body: str) -> None:
    model = project / "model"
    model.mkdir(exist_ok=True)
    (model / name).write_text(HEADER + "\n" + body, encoding="utf-8")


def _findings(project: Path) -> list[tuple[str, Severity, str]]:
    return [(f.code, f.severity, str(f.location)) for f in ModelStore(project).load().findings]


def test_broken_references(empty_project: Path) -> None:
    _write(
        empty_project,
        "elements.toml",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\nparent = "E-ZZZZZZZZ"\n',
    )
    _write(
        empty_project,
        "ports.toml",
        '[[port]]\nid = "P-AAAAAAAA"\nelement = "E-YYYYYYYY"\nname = "p"\n',
    )
    _write(
        empty_project,
        "connections.toml",
        '[[connection]]\nid = "C-AAAAAAAA"\nfrom = "P-AAAAAAAA"\nto = "P-XXXXXXXX"\n',
    )
    assert _findings(empty_project) == [
        ("D7", Severity.ERROR, "model/elements.toml:4 [E-AAAAAAAA].parent"),
        ("D7", Severity.ERROR, "model/ports.toml:4 [P-AAAAAAAA].element"),
        ("D7", Severity.ERROR, "model/connections.toml:4 [C-AAAAAAAA].to"),
    ]


def test_parent_cycle_reported_once(empty_project: Path) -> None:
    _write(
        empty_project,
        "elements.toml",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\nparent = "E-BBBBBBBB"\n\n'
        '[[element]]\nid = "E-BBBBBBBB"\nname = "b"\nparent = "E-AAAAAAAA"\n',
    )
    [finding] = ModelStore(empty_project).load().findings
    assert finding.code == "S2"
    assert "E-AAAAAAAA → E-BBBBBBBB → E-AAAAAAAA" in finding.message


def test_duplicate_names_and_positions(empty_project: Path) -> None:
    _write(
        empty_project,
        "elements.toml",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "same"\n\n'
        '[[element]]\nid = "E-BBBBBBBB"\nname = "same"\n',
    )
    _write(
        empty_project,
        "views.toml",
        '[[view]]\nid = "V-AAAAAAAA"\nname = "context"\nelements = [\n  "E-AAAAAAAA",\n]\n'
        'positions = [\n  { element = "E-BBBBBBBB", x = 0, y = 0 },\n]\n',
    )
    codes = {(code, location) for code, _, location in _findings(empty_project)}
    assert ("S3", "model/elements.toml:4 [E-AAAAAAAA].name") in codes
    assert ("S4", "model/views.toml:4 [V-AAAAAAAA].positions") in codes


def test_non_canonical_files_are_info_findings(empty_project: Path) -> None:
    model = empty_project / "model"
    model.mkdir()
    # Valid, but unsorted, without the header, and with a must = may interval.
    (model / "elements.toml").write_text(
        '[[element]]\nid = "E-BBBBBBBB"\nname = "b"\n'
        'version = { must = "semver:1.0.0", may = "semver:1.0.0" }\n\n'
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\n',
        encoding="utf-8",
    )
    assert _findings(empty_project) == [("S1", Severity.INFO, "model/elements.toml")]
    store = ModelStore(empty_project)
    store.save(store.load().model)
    assert ModelStore(empty_project).load().findings == ()
    text = (model / "elements.toml").read_text(encoding="utf-8")
    assert 'version = { exact = "semver:1.0.0" }' in text
    assert text.index("E-AAAAAAAA") < text.index("E-BBBBBBBB")
