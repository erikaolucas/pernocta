"""A project's own templates (ADR 0017 §1): `pernocta/templates/`, loaded beside the model."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta.model import Element, Model, TemplateEntry
from pernocta.store import LoadError, ModelStore
from pernocta.store.files import HEADER


def _write(project: Path, directory: str, stem: str, body: str) -> None:
    (project / directory).mkdir(exist_ok=True)
    (project / directory / f"{stem}.toml").write_text(HEADER + "\n" + body, encoding="utf-8")


def _problems(project: Path) -> list[str]:
    with pytest.raises(LoadError) as raised:
        ModelStore(project).load()
    return [str(problem) for problem in raised.value.problems]


ROOT = '[[element]]\nid = "E-TTTTTTTT"\nname = "pair"\n'
PART = '[[element]]\nid = "E-TTTTTTT1"\nname = "side"\nparents = [\n  "E-TTTTTTTT",\n]\n'


def test_templates_load_beside_the_model(empty_project: Path) -> None:
    _write(empty_project, "templates", "elements", PART + "\n" + ROOT)
    _write(
        empty_project,
        "model",
        "elements",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\ntemplates = [\n'
        '  { of = "custom:E-TTTTTTTT" },\n]\n',
    )
    result = ModelStore(empty_project).load()
    assert result.findings == ()
    assert sorted(result.templates.elements) == ["E-TTTTTTT1", "E-TTTTTTTT"]
    assert str(result.locate_template("element", "E-TTTTTTT1")) == (
        "templates/elements.toml:4 [E-TTTTTTT1]"
    )
    assert result.model.elements["E-AAAAAAAA"].templates == {TemplateEntry("custom:E-TTTTTTTT")}


def test_written_canonically(empty_project: Path) -> None:
    (empty_project / "pernocta.toml").write_text("format = 1\n", encoding="utf-8")
    store = ModelStore(empty_project)
    templates = Model(elements={"E-TTTTTTTT": Element("E-TTTTTTTT", "pair")})
    assert store.save(Model(), templates) == [Path("templates/elements.toml")]
    assert store.load().templates == templates
    assert store.save(Model()) == []  # without templates, they are left alone


def test_only_definite_errors_inside_templates(empty_project: Path) -> None:
    # A template port on an element with children isn't delegated (S7, info): not reported.
    # A port on a missing element is a broken reference (D7, error): reported.
    _write(empty_project, "templates", "elements", PART + "\n" + ROOT)
    _write(
        empty_project,
        "templates",
        "ports",
        '[[port]]\nid = "P-TTTTTTT1"\nelement = "E-ZZZZZZZZ"\nname = "q"\n'
        'direction = "produces"\n\n'
        '[[port]]\nid = "P-TTTTTTTT"\nelement = "E-TTTTTTTT"\nname = "p"\n'
        'direction = "produces"\n',
    )
    findings = ModelStore(empty_project).load().findings
    assert [(f.code, str(f.location)) for f in findings] == [
        ("D7", "templates/ports.toml:4 [P-TTTTTTT1].element")
    ]


def test_instance_roots_must_exist(empty_project: Path) -> None:
    _write(
        empty_project,
        "model",
        "elements",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\ntemplates = [\n'
        '  { of = "custom:E-TTTTTTT1", root = "E-ZZZZZZZ9" },\n]\n',
    )
    [finding] = ModelStore(empty_project).load().findings
    assert (finding.code, str(finding.location), finding.message) == (
        "D7",
        "model/elements.toml:4 [E-AAAAAAAA].templates",
        "instance root E-ZZZZZZZ9 does not exist",
    )


def test_entry_and_file_rules(empty_project: Path) -> None:
    _write(empty_project, "templates", "elements", ROOT)
    _write(
        empty_project,
        "model",
        "elements",
        # The same ID in the model and its templates; an element entry of the wrong type.
        '[[element]]\nid = "E-TTTTTTTT"\nname = "a"\ntemplates = [\n'
        '  { of = "custom:P-TTTTTTTT" },\n]\n',
    )
    _write(
        empty_project,
        "model",
        "ports",
        # Only elements are instance roots: a port's entry names its root.
        '[[port]]\nid = "P-AAAAAAAA"\nelement = "E-TTTTTTTT"\nname = "p"\n'
        'direction = "produces"\ntemplates = [\n  { of = "custom:P-TTTTTTTT" },\n]\n',
    )
    _write(empty_project, "templates", "views", "")
    problems = _problems(empty_project)
    assert "templates/views.toml: view records belong in the model" in problems
    assert any(
        "[E-TTTTTTTT].templates: item 1: of: expected a template reference `<owner>:E-…`" in p
        for p in problems
    )
    assert (
        "model/ports.toml:4 [P-AAAAAAAA]: every `templates` entry here names its `root`: only "
        "elements are instance roots"
    ) in problems


def test_ids_are_shared_with_the_model(empty_project: Path) -> None:
    _write(empty_project, "templates", "elements", ROOT)
    _write(empty_project, "model", "elements", '[[element]]\nid = "E-TTTTTTTT"\nname = "a"\n')
    assert _problems(empty_project) == [
        "templates/elements.toml:4 [E-TTTTTTTT]: ID E-TTTTTTTT is also used at "
        "model/elements.toml:4 [E-TTTTTTTT]"
    ]
