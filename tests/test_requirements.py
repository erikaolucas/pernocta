"""Requirement files (record-format §7): loading, links to the model, their generated
blocks, and requirements in the API and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from conftest import EXAMPLE, REPO, copy_example

from pernocta import api
from pernocta.cli import main
from pernocta.requirements import (
    headings,
    new_file_text,
    parse_requirement,
    render_block,
    slug,
)

PACKS = REPO / "tests" / "packs" / "quakelog"
PERSON = api.Actor("person", "tester")


@pytest.fixture
def example(tmp_path: Path) -> api.Session:
    root = tmp_path / "repo"
    copy_example(root)
    session = api.open_project(root, PACKS)
    session.lock(PERSON)
    return session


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
    return [f.code for f in session.check().findings]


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
    assert requirement.headings[0].line == 12
    assert requirement.block_line == 18


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("# no front matter\n", "doesn't start with front matter"),
        ("---\nid: R-AAAAAAAA\n", "no closing"),
        ("---\nid: [\n---\n", "isn't valid YAML"),
        ("---\n- a list\n---\n", "a mapping"),
        ("---\nid: E-AAAAAAAA\ntitle: t\nkind: functional\n---\n", "expected an R- ID"),
        ("---\nid: R-AAAAAAAA\nkind: functional\n---\n", "has a title"),
        ("---\nid: R-AAAAAAAA\ntitle: t\nkind: wish\n---\n", "expected one of"),
        ("---\nid: R-AAAAAAAA\ntitle: t\nkind: functional\nreferences: x\n---\n", "strings"),
    ],
)
def test_malformed_files_stop_loading(fresh: api.Session, text: str, message: str) -> None:
    _write(fresh, "R-AAAAAAAA-x.md", text)
    with pytest.raises(api.ProjectLoadError) as raised:
        fresh.check()
    assert any(message in p.message for p in raised.value.problems)


def test_duplicate_ids_stop_loading(fresh: api.Session) -> None:
    text = new_file_text("R-AAAAAAAA", "t", "functional", None)
    _write(fresh, "R-AAAAAAAA-one.md", text)
    _write(fresh, "R-AAAAAAAA-two.md", text)
    with pytest.raises(api.ProjectLoadError) as raised:
        fresh.check()
    assert "duplicate id R-AAAAAAAA" in raised.value.problems[0].message


def test_unknown_keys_and_misnamed_files(fresh: api.Session) -> None:
    text = "---\nid: R-AAAAAAAA\ntitle: t\nkind: quality\npriority: high\n---\n"
    _write(fresh, "R-BBBBBBBB-t.md", f"{text}\n{render_block([])}\n")
    found = {f.code: f for f in fresh.check().findings}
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
    d7 = sorted(f.message for f in example.check().findings if f.code == "D7")
    assert d7 == [
        "parent requirement R-0000000Y does not exist",
        "requirement R-0000000Z does not exist",
        "requirement R-3FC8JVSW has no section #nope",
    ]


def test_parent_cycles(fresh: api.Session) -> None:
    _write(fresh, "R-AAAAAAAA-a.md", new_file_text("R-AAAAAAAA", "a", "functional", "R-BBBBBBBB"))
    _write(fresh, "R-BBBBBBBB-b.md", new_file_text("R-BBBBBBBB", "b", "functional", "R-AAAAAAAA"))
    _write(fresh, "R-CCCCCCCC-c.md", new_file_text("R-CCCCCCCC", "c", "functional", "R-AAAAAAAA"))
    cycles = [f for f in fresh.check().findings if f.code == "RQ3"]
    assert [f.message for f in cycles] == ["`parent` cycle: R-AAAAAAAA → R-BBBBBBBB → R-AAAAAAAA"]


def test_unsatisfied_requirements_are_info(fresh: api.Session) -> None:
    _write(fresh, "R-AAAAAAAA-a.md", new_file_text("R-AAAAAAAA", "a", "external", None))
    (finding,) = fresh.check().findings
    assert (finding.code, str(finding.severity)) == ("D6", "info")


def test_stale_blocks_are_reported_and_formatted(example: api.Session) -> None:
    path = example.dir / "requirements" / "R-EY9YGQ5V-fetch-window.md"
    original = path.read_text(encoding="utf-8")
    path.write_text(original.replace("- [E-Z8H0AMQJ]", "- [E-Z8H0AMQX]"), encoding="utf-8")
    (stale,) = [f for f in example.check().findings if f.code == "RL2"]
    assert (stale.location.line, str(stale.severity)) == (18, "warning")
    checked = example.format(check_only=True)
    assert not checked.canonical
    assert list(checked.rewritten) == ["requirements/R-EY9YGQ5V-fetch-window.md"]
    example.format(actor=PERSON)
    assert path.read_text(encoding="utf-8") == original


def test_format_adds_a_missing_block(fresh: api.Session) -> None:
    text = "---\nid: R-AAAAAAAA\ntitle: a\nkind: functional\n---\n\nBody.\n"
    path = _write(fresh, "R-AAAAAAAA-a.md", text)
    assert "RL2" in _codes(fresh)
    fresh.format(actor=PERSON)
    assert path.read_text(encoding="utf-8") == f"{text}\n{render_block([])}\n"
    assert "RL2" not in _codes(fresh)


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
        "---\nid: R-AAAAAAAA\ntitle: a\nkind: functional\nreferences:\n"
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
        for f in fresh.check().findings
        if f.code == "D7"
    }
    assert found == {
        (
            7,
            "references",
            "reference `docs/design.md#title` names a heading #title that design.md doesn't have",
        ),
        (8, "references", "reference `src/gone.py` names a file that doesn't exist"),
        (10, "references", "reference `../outside.md` leads outside the project"),
        (14, None, "link `#nothing` names a heading #nothing that R-AAAAAAAA-a.md doesn't have"),
        (14, None, "link `img/missing.svg` names a file that doesn't exist"),
        (
            14,
            None,
            "link `R-BBBBBBBB-b.md#none` names a heading #none that R-BBBBBBBB-b.md doesn't have",
        ),
    }


# ---- the API


def test_get_a_requirement(example: api.Session) -> None:
    result = example.get("r-3fc8jvsw")
    assert result.ref.record_type == "requirement"
    assert result.record["file"] == "requirements/R-3FC8JVSW-deleted-events.md"
    hood = result.neighbourhood
    (satisfier,) = hood["satisfied_by"]
    assert (satisfier["ref"]["id"], satisfier["section"]) == ("E-D70BVZM8", "options")
    assert satisfier["ref"]["path"] is not None
    assert "options" in [h["slug"] for h in hood["headings"]]
    assert example.get("R-3FC8JVSW", depth=0).neighbourhood == {}
    with pytest.raises(api.UnknownReference):
        example.get("R-0000000Z")


def test_list_and_read_requirements(example: api.Session) -> None:
    page = example.list("requirement", limit=3)
    assert [i["id"] for i in page.items] == ["R-38JSYHRG", "R-3FC8JVSW", "R-EY9YGQ5V"]
    assert page.next == "R-SXTTFEN4"
    assert example.list("requirement", cursor=page.next).next is None
    resource = example.read_resource("pernocta://requirement/R-EY9YGQ5V")
    assert resource.mime_type == "text/markdown"
    path = example.dir / "requirements" / "R-EY9YGQ5V-fetch-window.md"
    assert resource.text == path.read_text(encoding="utf-8")


def test_new_requirement(fresh: api.Session) -> None:
    parent = fresh.new_requirement("Fetch a time window: of events", "functional", actor=PERSON)
    assert parent.file == f"requirements/{parent.id}-fetch-a-time-window-of-events.md"
    text = (fresh.dir / parent.file).read_text(encoding="utf-8")
    assert text.startswith(
        f"---\nid: {parent.id}\ntitle: 'Fetch a time window: of events'\nkind: functional\n---\n"
    )
    child = fresh.new_requirement("At most a day", "constraint", parent.id.lower(), PERSON)
    assert fresh.get(child.id).record["parent"] == parent.id
    assert [c["id"] for c in fresh.get(parent.id).neighbourhood["children"]] == [child.id]
    assert _codes(fresh) == ["D6", "D6"]  # nothing else: the files are current
    with pytest.raises(api.UsageError):
        fresh.new_requirement("t", "wish")
    with pytest.raises(api.UsageError):
        fresh.new_requirement("two\nlines", "functional")
    with pytest.raises(api.UnknownReference):
        fresh.new_requirement("t", "functional", "R-0000000Z")


# ---- the CLI


def test_req_new(tmp_path: Path) -> None:
    def run(*args: str) -> str:
        result = CliRunner().invoke(main, ["-C", str(tmp_path), *args], env={"NO_COLOR": "1"})
        assert result.exit_code == 0, result.output
        return result.stdout

    run("init")
    shown = run("req", "new", "Fetch a window", "--kind", "functional").strip()
    assert shown.startswith("pernocta/requirements/R-") and shown.endswith("-fetch-a-window.md")
    key = Path(shown).name[:10]
    created = json.loads(
        run("req", "new", "A day", "--kind", "constraint", "--parent", key, "--format", "json")
    )
    assert created["api"] == 0
    assert f"parent: {key}" in (tmp_path / "pernocta" / created["file"]).read_text("utf-8")
    assert "children:" in run("show", key)


def test_requirements_as_html(example: api.Session) -> None:
    made = example.new_requirement("Rendered safely", "functional", actor=PERSON)
    path = example.dir / made.file
    path.write_text(
        path.read_text(encoding="utf-8")
        + "\n## Why it matters\n\n<script>alert(1)</script>\n\n[bad](javascript:alert(1)) "
        "[good](https://example.com)\n\n## Why it matters\n",
        encoding="utf-8",
    )
    uri = f"pernocta://requirement/{made.id}"
    html = example.read_resource(uri, "text/html")
    assert html.mime_type == "text/html"
    assert '<h2 id="why-it-matters">' in html.text and '<h2 id="why-it-matters-1">' in html.text
    assert "<script>" not in html.text and "&lt;script&gt;" in html.text
    assert 'href="javascript' not in html.text  # left as text, not a link
    assert '<a href="https://example.com">good</a>' in html.text
    assert "title:" not in html.text  # no front matter
    assert example.read_resource(uri, "text/markdown").text == path.read_text(encoding="utf-8")
    with pytest.raises(api.UsageError):
        example.read_resource("pernocta://findings", "text/html")
