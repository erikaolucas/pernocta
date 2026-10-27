"""Requirement files (record-format §7): Markdown with YAML front matter.

People edit requirement files by hand. pernocta reads their front matter and headings, and
rewrites only the generated reverse-link block, byte for byte around it. The links
themselves are the elements' `satisfies` (structure-format §10, RL1).
"""

from __future__ import annotations

import io
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast

from markdown_it import MarkdownIt
from markdown_it.token import Token
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from pernocta.model.ids import is_id
from pernocta.store.problems import Finding, Location, Problem, Severity

RequirementKind = Literal["functional", "quality", "constraint", "external"]
KINDS: tuple[RequirementKind, ...] = ("functional", "quality", "constraint", "external")
KEYS = ("id", "title", "kind", "parent", "references")
DIRECTORY = Path("requirements")
BLOCK_BEGIN = "<!-- pernocta:begin implemented-by (generated from model/, do not edit) -->"
BLOCK_END = "<!-- pernocta:end implemented-by -->"
FILE_NAME = re.compile(r"(R-[0-9A-HJKMNP-TV-Z]{8})-([a-z0-9-]+)\.md")


@dataclass(frozen=True, slots=True)
class Heading:
    slug: str
    text: str
    line: int  # 1-based, in the file


@dataclass(frozen=True)
class Requirement:
    id: str
    title: str
    kind: RequirementKind
    file: Path  # relative to the pernocta/ directory
    text: str  # the whole file, as read
    parent: str | None = None
    references: tuple[str, ...] = ()
    headings: tuple[Heading, ...] = ()
    block_line: int | None = None  # where the generated block begins, if it has one
    front_matter: Mapping[str, Any] = field(default_factory=dict[str, Any])

    @property
    def slugs(self) -> Mapping[str, Heading]:
        return {heading.slug: heading for heading in self.headings}


@dataclass(frozen=True)
class Loaded:
    requirements: Mapping[str, Requirement]
    problems: tuple[Problem, ...]
    findings: tuple[Finding, ...]


def load_requirements(pernocta_dir: Path) -> Loaded:
    """Every requirement file in `requirements/`. Problems stop loading; findings don't."""
    found: dict[str, Requirement] = {}
    problems: list[Problem] = []
    findings: list[Finding] = []
    directory = pernocta_dir / DIRECTORY
    if not directory.is_dir():
        return Loaded({}, (), ())
    for path in sorted(directory.glob("*.md")):
        relative = path.relative_to(pernocta_dir)
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            problems.append(Problem(Location(file=relative), "not UTF-8"))
            continue
        requirement, file_problems, file_findings = parse_requirement(text, relative)
        problems += file_problems
        findings += file_findings
        if requirement is None:
            continue
        if requirement.id in found:
            other = found[requirement.id].file
            problems.append(
                Problem(Location(file=relative), f"duplicate id {requirement.id}, also in {other}")
            )
            continue
        found[requirement.id] = requirement
    return Loaded(dict(sorted(found.items())), tuple(problems), tuple(findings))


def parse_requirement(
    text: str, file: Path
) -> tuple[Requirement | None, list[Problem], list[Finding]]:
    """One requirement file: its front matter, headings and generated block."""
    where = Location(file=file)
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != "---":
        return None, [Problem(where, "doesn't start with front matter (a `---` line)")], []
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].rstrip("\r") == "---")
    except StopIteration:
        return None, [Problem(where, "front matter has no closing `---` line")], []
    try:
        data: object = _yaml().load("\n".join(lines[1:end]))  # pyright: ignore[reportUnknownMemberType]
    except YAMLError as error:
        return None, [Problem(where, f"front matter isn't valid YAML: {error}")], []
    if not isinstance(data, dict):
        return None, [Problem(where, "front matter is a mapping of keys to values")], []
    front = cast(dict[str, Any], data)
    problems: list[Problem] = []

    def problem(key: str, message: str) -> None:
        problems.append(Problem(Location(file=file, line=2, field=key), message))

    key = front.get("id")
    if not isinstance(key, str) or not is_id(key, "R"):
        problem("id", f"expected an R- ID, got {key!r}")
    title = front.get("title")
    if not isinstance(title, str) or not title.strip():
        problem("title", "a requirement has a title")
    kind = front.get("kind")
    if kind not in KINDS:
        problem("kind", f"expected one of {', '.join(KINDS)}, got {kind!r}")
    parent = front.get("parent")
    if parent is not None and (not isinstance(parent, str) or not is_id(parent, "R")):
        problem("parent", f"expected an R- ID, got {parent!r}")
    raw_references: object = front.get("references", [])
    references: list[str] = []
    if isinstance(raw_references, list):
        items = cast(list[object], raw_references)
        references = [item for item in items if isinstance(item, str)]
        if len(references) != len(items):
            problem("references", "expected a list of strings")
    else:
        problem("references", "expected a list of strings")
    if problems:
        return None, problems, []
    assert isinstance(key, str) and isinstance(title, str)
    findings: list[Finding] = []
    for extra in sorted(set(front) - set(KEYS)):
        findings.append(
            Finding(
                "RQ1",
                Severity.WARNING,
                f"unknown front-matter key {extra!r}",
                Location(file=file, line=2, record=key, field=extra),
            )
        )
    named = FILE_NAME.fullmatch(file.name)
    if named is None or named.group(1) != key:
        findings.append(
            Finding(
                "RQ2",
                Severity.WARNING,
                f"the file name should be `{key}-<slug>.md`: the ID in the front matter is the "
                "one that counts",
                Location(file=file, record=key),
            )
        )
    block = next((i + 1 for i, line in enumerate(lines) if line.strip() == BLOCK_BEGIN), None)
    requirement = Requirement(
        id=key,
        title=title,
        kind=cast(RequirementKind, kind),
        file=file,
        text=text,
        parent=cast(str | None, parent),
        references=tuple(references),
        headings=headings("\n".join(lines[end + 1 :]), first_line=end + 2),
        block_line=block,
        front_matter=front,
    )
    return requirement, [], findings


def _yaml() -> YAML:
    """YAML 1.2, safe: plain data only."""
    return YAML(typ="safe", pure=True)


# ---- headings (record-format §7.3)

_MARKDOWN = MarkdownIt("commonmark")


def headings(body: str, first_line: int = 1) -> tuple[Heading, ...]:
    """The headings of a Markdown body, with their slugs; `first_line` is the body's line."""
    tokens = _MARKDOWN.parse(body)
    found: list[Heading] = []
    seen: dict[str, int] = {}
    for index, token in enumerate(tokens):
        if token.type != "heading_open" or token.map is None:
            continue
        text = _plain(tokens[index + 1])
        base = slug(text)
        count = seen.get(base, 0)
        seen[base] = count + 1
        found.append(
            Heading(base if count == 0 else f"{base}-{count}", text, first_line + token.map[0])
        )
    return tuple(found)


def _plain(inline: Token) -> str:
    """A heading's plain text: its inline markup removed."""
    parts: list[str] = []
    for child in inline.children or []:
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
        elif child.type == "image":
            parts.append(_plain(child))
    return "".join(parts).strip()


def slug(text: str) -> str:
    """GitHub's anchor for a heading's plain text, before numbering duplicates."""
    kept = "".join(
        c for c in text.lower() if c in " -_" or unicodedata.category(c)[0] in ("L", "N")
    )
    return kept.replace(" ", "-")


# ---- the generated block (record-format §7.2)


def render_block(lines: Iterable[str]) -> str:
    body = "".join(f"{line}\n" for line in lines)
    return f"{BLOCK_BEGIN}\n{body}{BLOCK_END}"


def with_block(text: str, block: str) -> str:
    """The file with its generated block replaced, or appended after one blank line."""
    lines = text.split("\n")
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == BLOCK_BEGIN)
        end = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == BLOCK_END)
    except StopIteration:
        base = text if text.endswith("\n") else text + "\n"
        if not base.endswith("\n\n"):
            base += "\n"
        return f"{base}{block}\n"
    return "\n".join([*lines[:start], *block.split("\n"), *lines[end + 1 :]])


def new_file_text(key: str, title: str, kind: str, parent: str | None) -> str:
    """A new requirement file: its front matter, an empty body and an empty block."""
    front: dict[str, Any] = {"id": key, "title": title, "kind": kind}
    if parent is not None:
        front["parent"] = parent
    stream = io.StringIO()
    writer = _yaml()
    writer.default_flow_style = False
    writer.width = 4096
    # §7.1's order, not alphabetical (an attribute the stubs don't declare)
    writer.sort_base_mapping_type_on_output = False  # pyright: ignore[reportAttributeAccessIssue]
    writer.dump(front, stream)  # pyright: ignore[reportUnknownMemberType]
    return f"---\n{stream.getvalue()}---\n\n{render_block([])}\n"


def file_slug(title: str) -> str:
    """A readable file-name slug for a title (record-format §7.1)."""
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    words = re.findall(r"[a-z0-9]+", ascii_title.lower())
    return "-".join(words)[:60].rstrip("-") or "requirement"
