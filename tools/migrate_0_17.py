"""One-off migration to format 0.17.0 (ADR 0035): every file in pernocta's format says its
version.

    uv run python tools/migrate_0_17.py <directory>…

Under each directory:

- model, template and pack data files (found by their header) lose the version in the
  header's comment and gain `format = "0.17.0"` after it;
- `pernocta.toml`, `packs.lock` and `pack.toml` have `format = 1` replaced, and
  `pack.toml`'s `[code] api = 1` becomes `api = "0.0.0"`;
- requirement files (`requirements/*.md`) gain `format: 0.17.0` as their first key.

Files are changed as text, since the loader reads only versioned files. A file already
migrated is left alone. Lock hashes are not updated: lock the projects again afterwards.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

VERSION = "0.17.0"
LINE = f'format = "{VERSION}"'
HEADERS = ("# pernocta model file.", "# pernocta pack file.")
OLD_COMMENT = "Format: docs/spec/record-format.md, version 1."
NEW_COMMENT = "Format: docs/spec/record-format.md."
OLD_FORMAT = re.compile(r"^format = 1$", re.MULTILINE)


def record_file(text: str) -> str:
    lines = text.split("\n")
    header = 0
    while header < len(lines) and lines[header].startswith("#"):
        lines[header] = lines[header].replace(OLD_COMMENT, NEW_COMMENT)
        header += 1
    assert lines[header] == "", "a blank line follows the header"
    rest = lines[header + 1 :]
    body = [LINE, "", *rest] if rest != [""] else [LINE, ""]
    return "\n".join(lines[: header + 1] + body)


def config_file(text: str, pack_manifest: bool = False) -> str:
    text = text.replace(OLD_COMMENT, NEW_COMMENT)
    text, count = OLD_FORMAT.subn(LINE, text)
    assert count == 1, "one `format = 1`"
    if pack_manifest:
        text = re.sub(r"^api = 1$", 'api = "0.0.0"', text, flags=re.MULTILINE)
    return text


def requirement_file(text: str) -> str:
    assert text.startswith("---\n"), "front matter first"
    return f"---\nformat: {VERSION}\n" + text.removeprefix("---\n")


def migrate(path: Path) -> str | None:
    """The file's new text, or None if it isn't one to change."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        if path.parent.name != "requirements" or not text.startswith("---\n"):
            return None
        return None if text.startswith(f"---\nformat: {VERSION}\n") else requirement_file(text)
    if path.suffix not in (".toml", ".lock"):
        return None
    if LINE in text.split("\n"):
        return None
    if path.name in ("pernocta.toml", "packs.lock", "pack.toml"):
        return config_file(text, pack_manifest=path.name == "pack.toml")
    if text.startswith(HEADERS):
        return record_file(text)
    return None


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    for directory in map(Path, argv):
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or ".venv" in path.parts or ".git" in path.parts:
                continue
            new = migrate(path)
            if new is not None:
                path.write_text(new, encoding="utf-8", newline="\n")
                print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
