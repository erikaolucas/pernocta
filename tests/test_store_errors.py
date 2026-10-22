"""Load errors (record-format §6): precise, located, and all reported at once."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta.store import LoadError, ModelStore
from pernocta.store.files import HEADER


def _write(project: Path, name: str, body: str) -> None:
    model = project / "model"
    model.mkdir(exist_ok=True)
    (model / name).write_text(HEADER + "\n" + body, encoding="utf-8")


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
    assert "model/elements.toml:4 [E-AAAAAAAA].colour: unknown field" in problems
    assert (
        "model/elements.toml:4 [E-AAAAAAAA].name: expected a snake_case name, got 'Bad Name'"
        in problems
    )
    assert any(
        p.startswith("model/elements.toml:9 [X-12345678].id: expected a E- ID") for p in problems
    )
    assert any(
        p.startswith("model/elements.toml:9 [X-12345678].phases: item 1: expected one of")
        for p in problems
    )


def test_interval_rules(empty_project: Path) -> None:
    _write(
        empty_project,
        "ports.toml",
        '[[port]]\nid = "P-AAAAAAAA"\nelement = "E-AAAAAAAA"\nname = "p"\ndirection = "produces"\n'
        'protocol = { exact = "http", may = "http" }\nrole = { basis = "maybe" }\n',
    )
    problems = _problems(empty_project)
    assert any("protocol: `exact` cannot be combined" in p for p in problems)
    assert any("role: expected one of 'open', 'external'" in p for p in problems)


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
    _write(
        empty_project,
        "protocols.toml",
        '[[protocol]]\nname = "custom.p"\nrefines = "call"\nroles = [\n  "a",\n]\nmessages = [\n'
        '  "m",\n]\nmessage.m = { from = "a", to = "b", type = "any" }\n',
    )
    problems = _problems(empty_project)
    assert any("'repository' is outside the namespace of 'custom'" in p for p in problems)
    assert any("abstract (`refines`) or an alias (`definition`), not both" in p for p in problems)
    assert any("must include @<version>" in p for p in problems)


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
    assert any("duplicate id E-AAAAAAAA, also at model/elements.toml:4" in p for p in problems)
    assert any("unexpected top-level key 'port'" in p for p in problems)
    assert "model/notes.toml: unknown model file" in problems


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
    (project / "pernocta.toml").write_text(
        "format = 2\n[model.shards]\nprotocol = 1\n", encoding="utf-8"
    )
    with pytest.raises(LoadError) as error:
        ModelStore(project).load()
    messages = [problem.message for problem in error.value.problems]
    assert "format 2 is newer than this pernocta supports (1)" in messages
    assert "`model.shards`: 'protocol' is not an ID-keyed record type" in messages
