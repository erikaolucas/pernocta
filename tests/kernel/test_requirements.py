"""Requirement files (record-format §7): loading, links to the model, their generated
blocks, and requirements in the API and CLI."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta import api
from pernocta.requirements import (
    headings,
    new_file_text,
    parse_requirement,
    render_block,
    slug,
)
from tests.support import EXAMPLE


@pytest.fixture
def fresh(tmp_path: Path) -> api.Session:
    api.init(tmp_path)
    return api.open_project(tmp_path)


def _write(session: api.Session, name: str, text: str) -> Path:
    path = session.dir / "requirements" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _codes(session: api.Session) -> list[str]:
    return [f.code for f in session.load().findings]


# ---- parsing


def test_slugs_follow_github() -> None:
    assert slug("Acceptance criteria") == "acceptance-criteria"
    assert slug("What `fetch` does: 2 cases!") == "what-fetch-does-2-cases"
    assert slug("Über  größe") == "über--größe"


def test_headings_have_slugs_lines_and_numbered_duplicates() -> None:
    body = "intro\n\n## Options\n\ntext\n\n## *Options*\n\n### `fetch` & co\n"
    found = headings(body, first_line=10)
    assert [(h.slug, h.text, h.line) for h in found] == [
        ("options", "Options", 12),
        ("options-1", "Options", 16),
        ("fetch--co", "fetch & co", 18),
    ]


def test_a_requirement_file() -> None:
    text = (EXAMPLE / "requirements" / "R-EY9YGQ5V-fetch-window.md").read_text(encoding="utf-8")
    requirement, problems, findings = parse_requirement(
        text, Path("requirements/R-EY9YGQ5V-fetch-window.md")
    )
    assert (problems, findings) == ([], [])
    assert requirement is not None
    assert requirement.kind == "functional"
    assert requirement.references == ("https://earthquake.usgs.gov/fdsnws/event/1/",)
    assert list(requirement.slugs) == ["acceptance-criteria"]
    assert requirement.headings[0].line == 13
    assert requirement.block_line == 19


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("# no front matter\n", "doesn't start with front matter"),
        ("---\nid: R-AAAAAAAA\n", "no closing"),
        ("---\nformat: 0.18.0\nid: [\n---\n", "isn't valid YAML"),
        ("---\n- a list\n---\n", "a mapping"),
        ("---\nid: R-AAAAAAAA\ntitle: t\nkind: functional\n---\n", "no format version"),
        ("---\nformat: 0.16.0\nid: R-AAAAAAAA\ntitle: t\nkind: functional\n---\n", "format 0.16.0"),
        (
            "---\nformat: 0.18.0\nid: E-AAAAAAAA\ntitle: t\nkind: functional\n---\n",
            "expected an R- ID",
        ),
        ("---\nformat: 0.18.0\nid: R-AAAAAAAA\nkind: functional\n---\n", "has a title"),
        ("---\nformat: 0.18.0\nid: R-AAAAAAAA\ntitle: t\nkind: wish\n---\n", "expected one of"),
        (
            "---\nformat: 0.18.0\nid: R-AAAAAAAA\ntitle: t\nkind: functional\nreferences: x\n---\n",
            "strings",
        ),
    ],
)
def test_malformed_files_stop_loading(fresh: api.Session, text: str, message: str) -> None:
    _write(fresh, "R-AAAAAAAA-x.md", text)
    with pytest.raises(api.ProjectLoadError) as raised:
        fresh.load()
    assert any(message in p.message for p in raised.value.problems)


def test_duplicate_ids_stop_loading(fresh: api.Session) -> None:
    text = new_file_text("R-AAAAAAAA", "t", "functional", None)
    _write(fresh, "R-AAAAAAAA-one.md", text)
    _write(fresh, "R-AAAAAAAA-two.md", text)
    with pytest.raises(api.ProjectLoadError) as raised:
        fresh.load()
    assert "duplicate id R-AAAAAAAA" in raised.value.problems[0].message


def test_unknown_keys_and_misnamed_files(fresh: api.Session) -> None:
    text = "---\nformat: 0.18.0\nid: R-AAAAAAAA\ntitle: t\nkind: quality\npriority: high\n---\n"
    _write(fresh, "R-BBBBBBBB-t.md", f"{text}\n{render_block([])}\n")
    found = {f.code: f for f in fresh.load().findings}
    assert found["RQ1"].location.field == "priority"
    assert found["RQ2"].location.record == "R-AAAAAAAA"


# ---- links


def test_the_example_is_linked_and_current(example: api.Session) -> None:
    codes = _codes(example)
    assert not {"D7", "RL2", "RQ3"} & set(codes)
    # Every example requirement is satisfied, so none has D6.
    assert "D6" not in codes


def test_missing_requirements_sections_and_parents(example: api.Session) -> None:
    elements = example.dir / "model" / "elements.toml"
    text = elements.read_text(encoding="utf-8")
    text = text.replace('"R-3FC8JVSW#options"', '"R-3FC8JVSW#nope"')
    text = text.replace('"R-38JSYHRG"', '"R-0000000Z"')
    elements.write_text(text, encoding="utf-8")
    requirement = example.dir / "requirements" / "R-SXTTFEN4-idempotent-upsert.md"
    requirement.write_text(
        requirement.read_text(encoding="utf-8").replace("---\n", "---\nparent: R-0000000Y\n", 1),
        encoding="utf-8",
    )
    d7 = sorted(f.message for f in example.load().findings if f.code == "D7")
    assert d7 == [
        "parent requirement R-0000000Y does not exist",
        "requirement R-0000000Z does not exist",
        "requirement R-3FC8JVSW has no section #nope",
    ]


def test_parent_cycles(fresh: api.Session) -> None:
    _write(fresh, "R-AAAAAAAA-a.md", new_file_text("R-AAAAAAAA", "a", "functional", "R-BBBBBBBB"))
    _write(fresh, "R-BBBBBBBB-b.md", new_file_text("R-BBBBBBBB", "b", "functional", "R-AAAAAAAA"))
    _write(fresh, "R-CCCCCCCC-c.md", new_file_text("R-CCCCCCCC", "c", "functional", "R-AAAAAAAA"))
    cycles = [f for f in fresh.load().findings if f.code == "RQ3"]
    assert [f.message for f in cycles] == ["`parent` cycle: R-AAAAAAAA → R-BBBBBBBB → R-AAAAAAAA"]


def test_unsatisfied_requirements_are_info(fresh: api.Session) -> None:
    _write(fresh, "R-AAAAAAAA-a.md", new_file_text("R-AAAAAAAA", "a", "external", None))
    (finding,) = fresh.load().findings
    assert (finding.code, str(finding.severity)) == ("D6", "info")


def test_stale_references_and_links(fresh: api.Session) -> None:
    root = fresh.dir.parent
    (root / "docs").mkdir()
    (root / "docs" / "design.md").write_text("---\ntitle: x\n---\n# Storage\n", "utf-8")
    (root / "src").mkdir()
    (root / "src" / "store.py").write_text("", "utf-8")
    _write(
        fresh,
        "R-BBBBBBBB-b.md",
        new_file_text("R-BBBBBBBB", "b", "functional", None).replace(
            "---\n\n", "---\n\n## Scope\n\n", 1
        ),
    )
    front = (
        "---\nformat: 0.18.0\nid: R-AAAAAAAA\ntitle: a\nkind: functional\nreferences:\n"
        "  - docs/design.md#storage\n  - docs/design.md#title\n  - src/gone.py\n"
        "  - https://example.com/nowhere\n  - ../outside.md\n---\n"
    )
    body = (
        "\nSee [the store](../../src/store.py), [scope](R-BBBBBBBB-b.md#scope) and\n"
        "[here](#nothing), ![a diagram](img/missing.svg) and [b](R-BBBBBBBB-b.md#none).\n"
        "Also [web](https://example.com) and [line](../../src/store.py#L12).\n\n"
    )
    _write(fresh, "R-AAAAAAAA-a.md", f"{front}{body}{render_block([])}\n")
    found = {
        (f.location.line, f.location.field, f.message)
        for f in fresh.load().findings
        if f.code == "D7"
    }
    assert found == {
        (
            8,
            "references",
            "reference `docs/design.md#title` names a heading #title that design.md doesn't have",
        ),
        (9, "references", "reference `src/gone.py` names a file that doesn't exist"),
        (11, "references", "reference `../outside.md` leads outside the project"),
        (15, None, "link `#nothing` names a heading #nothing that R-AAAAAAAA-a.md doesn't have"),
        (15, None, "link `img/missing.svg` names a file that doesn't exist"),
        (
            15,
            None,
            "link `R-BBBBBBBB-b.md#none` names a heading #none that R-BBBBBBBB-b.md doesn't have",
        ),
    }


# ---- the API


# ---- the CLI
