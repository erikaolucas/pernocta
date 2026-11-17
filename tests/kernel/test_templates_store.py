"""A project's own templates (ADR 0017 §1, ADR 0026 §2): `pernocta/templates/<name>/`, one
directory per template, loaded beside the model."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta import format_version
from pernocta.model import Element, Instance, Model, TemplateEntry
from pernocta.store import LoadError, ModelStore
from tests.support import PREAMBLE


def _write(project: Path, directory: str, stem: str, body: str) -> None:
    (project / directory).mkdir(parents=True, exist_ok=True)
    (project / directory / f"{stem}.toml").write_text(PREAMBLE + "\n" + body, encoding="utf-8")


def _problems(project: Path) -> list[str]:
    with pytest.raises(LoadError) as raised:
        ModelStore(project).load()
    return [str(problem) for problem in raised.value.problems]


SIDE = '[[element]]\nid = "E-TTTTTTTT"\nname = "side"\n'
PART = '[[element]]\nid = "E-TTTTTTT1"\nname = "part"\nparent = "E-TTTTTTTT"\n'
INSTANCE = '[[instance]]\nid = "T-AAAAAAAA"\ntemplate = "custom:pair"\n'


def test_templates_load_beside_the_model(empty_project: Path) -> None:
    _write(empty_project, "templates/pair", "elements", PART + "\n" + SIDE)
    _write(empty_project, "model", "instances", INSTANCE)
    _write(
        empty_project,
        "model",
        "elements",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\ntemplates = [\n'
        '  { of = "custom:E-TTTTTTTT", instance = "T-AAAAAAAA" },\n]\n',
    )
    result = ModelStore(empty_project).load()
    assert [f.code for f in result.findings] == []
    assert sorted(result.templates.elements) == ["E-TTTTTTT1", "E-TTTTTTTT"]
    assert result.templates.templates() == ("pair",)
    assert result.templates.path("E-TTTTTTT1") == "pair.side.part"
    assert str(result.locate_template("element", "E-TTTTTTT1")) == (
        "templates/pair/elements.toml:6 [E-TTTTTTT1]"
    )
    assert result.model.elements["E-AAAAAAAA"].templates == {
        TemplateEntry("custom:E-TTTTTTTT", "T-AAAAAAAA")
    }
    assert result.model.instances == {"T-AAAAAAAA": Instance("T-AAAAAAAA", "custom:pair")}


def test_written_canonically(empty_project: Path) -> None:
    (empty_project / "pernocta.toml").write_text(format_version.LINE, encoding="utf-8")
    store = ModelStore(empty_project)
    templates = Model(
        elements={
            "E-TTTTTTTT": Element("E-TTTTTTTT", "side"),
            "E-TTTTTTT1": Element("E-TTTTTTT1", "part", parent="E-TTTTTTTT"),
            "E-VVVVVVVV": Element("E-VVVVVVVV", "other"),
        },
        template_of={"E-TTTTTTTT": "pair", "E-VVVVVVVV": "solo"},
    )
    assert store.save(Model(), templates) == [
        Path("templates/pair/elements.toml"),
        Path("templates/solo/elements.toml"),
    ]
    loaded = store.load().templates
    assert loaded.elements == templates.elements
    assert loaded.template_name(loaded.elements["E-TTTTTTT1"]) == "pair"
    assert store.save(Model()) == []  # without templates, they are left alone
    # A template whose last record goes is removed with its directory.
    store.save(Model(), Model(elements={}, template_of={}))
    assert not (empty_project / "templates" / "pair").exists()


def test_only_definite_errors_inside_templates(empty_project: Path) -> None:
    # A template port on an element with children isn't delegated (S7, info): not reported.
    # A port on a missing element is a broken reference (D7, error): reported.
    _write(empty_project, "templates/pair", "elements", PART + "\n" + SIDE)
    _write(
        empty_project,
        "templates/pair",
        "ports",
        '[[port]]\nid = "P-TTTTTTT1"\nelement = "E-ZZZZZZZZ"\nname = "q"\n'
        'direction = "produces"\n\n'
        '[[port]]\nid = "P-TTTTTTTT"\nelement = "E-TTTTTTTT"\nname = "p"\n'
        'direction = "produces"\n',
    )
    findings = ModelStore(empty_project).load().findings
    assert [(f.code, str(f.location)) for f in findings] == [
        ("D7", "templates/pair/ports.toml:6 [P-TTTTTTT1].element")
    ]


def test_instances_must_exist(empty_project: Path) -> None:
    _write(
        empty_project,
        "model",
        "elements",
        '[[element]]\nid = "E-AAAAAAAA"\nname = "a"\ntemplates = [\n'
        '  { of = "custom:E-TTTTTTT1", instance = "T-ZZZZZZZ9" },\n]\n',
    )
    [finding] = ModelStore(empty_project).load().findings
    assert (finding.code, str(finding.location), finding.message) == (
        "D7",
        "model/elements.toml:6 [E-AAAAAAAA].templates",
        "instance T-ZZZZZZZ9 does not exist",
    )


def test_entry_and_file_rules(empty_project: Path) -> None:
    _write(empty_project, "templates/pair", "elements", SIDE)
    _write(
        empty_project,
        "model",
        "elements",
        # The same ID in the model and its templates; an element entry of the wrong type;
        # an entry with a field entries don't have.
        '[[element]]\nid = "E-TTTTTTTT"\nname = "a"\ntemplates = [\n'
        '  { of = "custom:P-TTTTTTTT", instance = "T-AAAAAAAA" },\n'
        '  { of = "custom:E-TTTTTTTT", root = "E-AAAAAAAA" },\n]\n',
    )
    _write(empty_project, "templates/pair", "views", "")
    _write(empty_project, "templates", "elements", "")  # a file, not a template's directory
    problems = _problems(empty_project)
    assert "templates/pair/views.toml: unknown template file" in problems
    assert "templates/elements.toml: unknown template file: a template is a directory" in problems
    assert any(
        "[E-TTTTTTTT].templates: item 1: of: expected a template reference `<owner>:E-…`" in p
        for p in problems
    )
    assert any("item 2: root: unknown field" in p for p in problems)


def test_records_stay_within_their_template(empty_project: Path) -> None:
    _write(empty_project, "templates/pair", "elements", SIDE)
    _write(
        empty_project,
        "templates/other",
        "elements",
        '[[element]]\nid = "E-TTTTTTT2"\nname = "in_other"\nparent = "E-TTTTTTTT"\n',
    )
    [problem] = _problems(empty_project)
    assert problem.startswith("templates/other/elements.toml:6 [E-TTTTTTT2]: belongs to template")
    assert "refers to E-TTTTTTTT, of template pair" in problem


def test_ids_are_shared_with_the_model(empty_project: Path) -> None:
    _write(empty_project, "templates/pair", "elements", SIDE)
    _write(empty_project, "model", "elements", '[[element]]\nid = "E-TTTTTTTT"\nname = "a"\n')
    assert _problems(empty_project) == [
        "templates/pair/elements.toml:6 [E-TTTTTTTT]: ID E-TTTTTTTT is also used at "
        "model/elements.toml:6 [E-TTTTTTTT]"
    ]
