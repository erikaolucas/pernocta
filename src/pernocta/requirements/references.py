"""Stale references in requirement files: drift between their prose and the repository.

| Code | Finding |
|---|---|
| D7 | A front-matter `references` path, or a relative link in the body, to a file that |
|    | doesn't exist or lies outside the project; or a `#anchor` naming a heading that a |
|    | Markdown file doesn't have |

People and agents edit requirement files by hand, so what they point to drifts as the
repository changes. URLs aren't checked: checks run offline (P7). An anchor into a file
that isn't Markdown isn't checked either.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from pernocta import files
from pernocta.requirements import Requirement, headings
from pernocta.store.problems import Finding, Location, Severity

_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:|//")
_MARKDOWN = (".md", ".markdown")


def reference_findings(
    requirements: Mapping[str, Requirement], pernocta_dir: Path, root: Path
) -> list[Finding]:
    by_file = {(pernocta_dir / r.file).resolve(): r for r in requirements.values()}
    checker = _Checker(by_file, root.resolve())
    findings: list[Finding] = []
    for requirement in sorted(requirements.values(), key=lambda r: r.file):
        here = (pernocta_dir / requirement.file).resolve()
        for reference in requirement.references:
            # Front-matter references are relative to the project root (record-format §7.1).
            problem = checker.problem(reference, root, here)
            if problem is not None:
                line = requirement.reference_lines.get(reference, 2)
                where = Location(requirement.file, line, requirement.id, "references")
                findings.append(_finding(f"reference `{reference}` {problem}", where))
        for link in requirement.links:
            # Links in the body are relative to the file, as Markdown renders them.
            problem = checker.problem(link.target, here.parent, here)
            if problem is not None:
                where = Location(requirement.file, link.line, requirement.id)
                findings.append(_finding(f"link `{link.target}` {problem}", where))
    return findings


def _finding(message: str, where: Location) -> Finding:
    return Finding("D7", Severity.ERROR, message, where)


class _Checker:
    def __init__(self, requirements: Mapping[Path, Requirement], root: Path) -> None:
        self.requirements = requirements
        self.root = root
        self.slugs: dict[Path, frozenset[str] | None] = {}

    def problem(self, target: str, base: Path, here: Path) -> str | None:
        """What is wrong with a target, or None if nothing is (or it can't be checked)."""
        if not target or _SCHEME.match(target):
            return None
        path_part, _, anchor = target.partition("#")
        if not path_part:
            path = here
        elif path_part.startswith("/"):
            path = (self.root / path_part.lstrip("/")).resolve()
        else:
            path = (base / path_part).resolve()
        if not path.is_relative_to(self.root):
            return "leads outside the project"
        if not files.exists(path):
            return "names a file that doesn't exist"
        if anchor and path.suffix.lower() in _MARKDOWN:
            slugs = self._slugs(path)
            if slugs is not None and anchor not in slugs:
                return f"names a heading #{anchor} that {path.name} doesn't have"
        return None

    def _slugs(self, path: Path) -> frozenset[str] | None:
        if path not in self.slugs:
            requirement = self.requirements.get(path)
            if requirement is not None:
                self.slugs[path] = frozenset(requirement.slugs)
            else:
                self.slugs[path] = _file_slugs(path)
        return self.slugs[path]


def _file_slugs(path: Path) -> frozenset[str] | None:
    """The heading slugs of a Markdown file, front matter skipped; None if unreadable."""
    try:
        text = files.read_text(path)
    except (OSError, UnicodeDecodeError):
        return None
    lines = text.split("\n")
    if lines and lines[0].rstrip("\r") == "---":
        end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r") == "---"), None)
        if end is not None:
            lines = lines[end + 1 :]
    found: Iterable[str] = (h.slug for h in headings("\n".join(lines)))
    return frozenset(found)
