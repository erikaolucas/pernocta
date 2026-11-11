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
        '[[port]]\nid = "P-AAAAAAAA"\nelement = "E-YYYYYYYY"\nname = "p"\ndirection = "produces"\n',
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


def _element(id: str, name: str, parent: str | None = None) -> str:
    return f'[[element]]\nid = "{id}"\nname = "{name}"\n' + (
        f'parent = "{parent}"\n' if parent else ""
    )


def test_sibling_names_and_cycles(empty_project: Path) -> None:
    # Names are unique among one parent's children: two `same` clash in a, and the one in b
    # doesn't. g and h contain each other.
    _write(
        empty_project,
        "elements.toml",
        "\n".join(
            [
                _element("E-AAAAAAAA", "a"),
                _element("E-BBBBBBBB", "b"),
                _element("E-CCCCCCCC", "same", "E-AAAAAAAA"),
                _element("E-DDDDDDDD", "same", "E-AAAAAAAA"),
                _element("E-FFFFFFFF", "same", "E-BBBBBBBB"),
                _element("E-GGGGGGGG", "g", "E-HHHHHHHH"),
                _element("E-HHHHHHHH", "h", "E-GGGGGGGG"),
            ]
        ),
    )
    findings = ModelStore(empty_project).load().findings
    assert [(f.code, f.message) for f in findings] == [
        ("S2", "`parent` cycle: E-GGGGGGGG → E-HHHHHHHH → E-GGGGGGGG"),
        ("S3", "sibling element name 'same' is also used by E-DDDDDDDD"),
    ]


def test_parents_is_refused(empty_project: Path) -> None:
    """Revision 13 (ADR 0026): containment is a tree, and the old field says so."""
    import pytest

    from pernocta.store import LoadError

    _write(
        empty_project,
        "elements.toml",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\nparents = [\n  "E-ZZZZZZZZ",\n]\n',
    )
    with pytest.raises(LoadError) as raised:
        ModelStore(empty_project).load()
    assert "`parents` became `parent`" in str(raised.value.problems[0])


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
        'expanded = [\n  "E-BBBBBBBB",\n]\n',
    )
    codes = {(code, location) for code, _, location in _findings(empty_project)}
    assert ("S3", "model/elements.toml:4 [E-AAAAAAAA].name") in codes
    assert ("S4", "model/views.toml:4 [V-AAAAAAAA].expanded") in codes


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


_E = '[[element]]\nid = "{id}"\nname = "{name}"\n'
_P = '[[port]]\nid = "{id}"\nelement = "{element}"\nname = "{name}"\ndirection = "{direction}"\n'


def test_ports_parents_and_affected_by(empty_project: Path) -> None:
    _write(
        empty_project,
        "elements.toml",
        _E.format(id="E-AAAAAAAA", name="parent")
        + 'binds = [\n  "path:src/**",\n]\n\n'
        + _E.format(id="E-BBBBBBBB", name="child")
        + 'parent = "E-AAAAAAAA"\n\n'
        + _E.format(id="E-CCCCCCCC", name="other"),
    )
    _write(
        empty_project,
        "ports.toml",
        # P-A..: the parent's own port, listing its child's input (S7, S9, but no S8).
        _P.format(id="P-AAAAAAAA", element="E-AAAAAAAA", name="out", direction="produces")
        + 'affected_by.data = [\n  "P-BBBBBBBB",\n]\n\n'
        # P-B..: a consuming port with affected_by (S8).
        + _P.format(id="P-BBBBBBBB", element="E-BBBBBBBB", name="in", direction="consumes")
        + 'affected_by.data = [\n  "unmodelled",\n]\n\n'
        # P-C..: lists another element's port and a missing port (S8, D7).
        + _P.format(id="P-CCCCCCCC", element="E-BBBBBBBB", name="out", direction="produces")
        + 'affected_by.data = [\n  "P-DDDDDDDD",\n  "P-ZZZZZZZZ",\n  "unmodelled",\n]\n\n'
        + _P.format(id="P-DDDDDDDD", element="E-CCCCCCCC", name="in", direction="consumes"),
    )
    _write(
        empty_project,
        "connections.toml",
        # Backwards: from a consuming port to a producing one (S5 twice).
        '[[connection]]\nid = "C-AAAAAAAA"\nfrom = "P-DDDDDDDD"\nto = "P-CCCCCCCC"\n',
    )
    assert _findings(empty_project) == [
        ("D7", Severity.ERROR, "model/ports.toml:22 [P-CCCCCCCC].affected_by.data"),
        ("S5", Severity.ERROR, "model/connections.toml:4 [C-AAAAAAAA].from"),
        ("S5", Severity.ERROR, "model/connections.toml:4 [C-AAAAAAAA].to"),
        ("S6", Severity.ERROR, "model/elements.toml:4 [E-AAAAAAAA].binds"),
        ("S7", Severity.INFO, "model/ports.toml:4 [P-AAAAAAAA].element"),
        ("S9", Severity.WARNING, "model/ports.toml:4 [P-AAAAAAAA].affected_by"),
        ("S8", Severity.WARNING, "model/ports.toml:13 [P-BBBBBBBB].affected_by"),
        ("S8", Severity.WARNING, "model/ports.toml:22 [P-CCCCCCCC].affected_by.data"),
    ]


def test_invariant_references(empty_project: Path) -> None:
    _write(empty_project, "elements.toml", _E.format(id="E-AAAAAAAA", name="a"))
    _write(
        empty_project,
        "invariants.toml",
        '[[invariant]]\nid = "I-AAAAAAAA"\nkind = "data"\nshape = "no_path"\n'
        'from = [\n  "E-AAAAAAAA",\n]\nto = [\n  "P-ZZZZZZZZ",\n]\n',
    )
    [finding] = ModelStore(empty_project).load().findings
    assert (finding.code, str(finding.location)) == (
        "D7",
        "model/invariants.toml:4 [I-AAAAAAAA].to",
    )
    assert "port P-ZZZZZZZZ does not exist" in finding.message
