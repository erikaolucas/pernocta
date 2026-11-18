"""Load errors (record-format §6): precise, located, and all reported at once."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta import format_version
from pernocta.store import LoadError, ModelStore
from tests.support import PREAMBLE


def _write(project: Path, name: str, body: str) -> None:
    model = project / "model"
    model.mkdir(exist_ok=True)
    (model / name).write_text(PREAMBLE + "\n" + body, encoding="utf-8")


def _problems(project: Path) -> list[str]:
    with pytest.raises(LoadError) as error:
        ModelStore(project).load()
    return [str(problem) for problem in error.value.problems]


def test_invalid_toml(empty_project: Path) -> None:
    _write(empty_project, "elements.toml", "[[element]\n")
    [problem] = _problems(empty_project)
    assert problem.startswith("model/elements.toml: invalid TOML")


def test_field_errors_are_located_and_all_reported(empty_project: Path) -> None:
    _write(
        empty_project,
        "elements.toml",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "Bad Name"\ncolour = "red"\n\n'
        '[[element]]\nid = "X-12345678"\nname = "ok"\nphases = [\n  "sometime",\n]\n',
    )
    problems = _problems(empty_project)
    assert "model/elements.toml:6 [E-AAAAAAAA].colour: unknown field" in problems
    assert (
        "model/elements.toml:6 [E-AAAAAAAA].name: expected a snake_case name, got 'Bad Name'"
        in problems
    )
    assert any(
        p.startswith("model/elements.toml:11 [X-12345678].id: expected a E- ID") for p in problems
    )
    assert any(
        p.startswith("model/elements.toml:11 [X-12345678].phases: item 1: expected one of")
        for p in problems
    )


def test_interval_rules(empty_project: Path) -> None:
    _write(
        empty_project,
        "ports.toml",
        '[[port]]\nid = "P-AAAAAAAA"\nelement = "E-AAAAAAAA"\nname = "p"\ndirection = "produces"\n'
        'type = { exact = "any", may = "any" }\n',
    )
    _write(
        empty_project,
        "connections.toml",
        '[[connection]]\nid = "C-AAAAAAAA"\nfrom = "P-AAAAAAAA"\nto = "P-AAAAAAAA"\n'
        'type = { basis = "maybe" }\n',
    )
    problems = _problems(empty_project)
    assert any("type: `exact` cannot be combined" in p for p in problems)
    assert any("type: expected one of 'open', 'external'" in p for p in problems)


def test_custom_names_and_type_records(empty_project: Path) -> None:
    _write(
        empty_project,
        "kinds.toml",
        '[[kind]]\nname = "repository"\nrefines = [\n  "component",\n]\n',
    )
    _write(
        empty_project,
        "types.toml",
        '[[type]]\nname = "custom.t"\nrefines = [\n  "a",\n]\ndefinition = "b"\n',
    )
    _write(empty_project, "protocols.toml", "")
    problems = _problems(empty_project)
    assert any("'repository' is outside the namespace of 'custom'" in p for p in problems)
    assert any("abstract (`refines`) or an alias (`definition`), not both" in p for p in problems)
    assert "model/protocols.toml: unknown record file" in problems


def test_duplicates_wrong_top_level_and_unknown_files(empty_project: Path) -> None:
    _write(
        empty_project,
        "elements.toml",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\n\n'
        '[[element]]\nid = "E-AAAAAAAA"\nname = "b"\n',
    )
    _write(
        empty_project,
        "views.toml",
        '[[port]]\nid = "P-AAAAAAAA"\nelement = "E-AAAAAAAA"\nname = "p"\n',
    )
    _write(empty_project, "notes.toml", "")
    problems = _problems(empty_project)
    assert any("duplicate id E-AAAAAAAA, also at model/elements.toml:6" in p for p in problems)
    assert any("unexpected top-level key 'port'" in p for p in problems)
    assert "model/notes.toml: unknown record file" in problems


def test_bindings_and_requirement_references(empty_project: Path) -> None:
    _write(
        empty_project,
        "elements.toml",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\n'
        'binds = [\n  "path:../outside",\n  "nocolon",\n]\n'
        'satisfies = [\n  "R-1234",\n]\n',
    )
    problems = _problems(empty_project)
    [binds] = [p for p in problems if ".binds:" in p]
    assert "item 1: path globs are relative" in binds
    assert "item 2: expected `<scheme>:<value>`" in binds
    assert any("expected a requirement reference" in p for p in problems)


def test_config_errors(tmp_path: Path) -> None:
    project = tmp_path / "pernocta"
    project.mkdir()
    with pytest.raises(LoadError, match=r"no pernocta\.toml"):
        ModelStore(project).load()
    config = project / "pernocta.toml"
    config.write_text("format = 2\n[model.shards]\nprotocol = 1\n", encoding="utf-8")
    with pytest.raises(LoadError) as error:
        ModelStore(project).load()
    # A file of another format version is not read any further (ADR 0035).
    assert [problem.message for problem in error.value.problems] == [
        "format 2: this pernocta reads only format 0.18.0 (ADR 0035)"
    ]
    config.write_text(format_version.LINE + "[model.shards]\nprotocol = 1\n", encoding="utf-8")
    with pytest.raises(LoadError) as error:
        ModelStore(project).load()
    messages = [problem.message for problem in error.value.problems]
    assert "`model.shards`: 'protocol' is not an ID-keyed record type" in messages
