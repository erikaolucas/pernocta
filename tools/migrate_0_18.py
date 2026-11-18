"""One-off migration from format 0.17.0 to 0.18.0 (ADR 0030 §1–§2, ADR 0035).

    uv run python tools/migrate_0_18.py <directory>…

Under each directory, in files of format 0.17.0:

- the format version becomes 0.18.0: `format = "0.18.0"` in TOML files, `format: 0.18.0` in
  requirement front matter;
- a domain's `grammar = "<name>"` becomes `grammars = ["<name>"]`, in canonical form;
- `pack.toml`'s `[code] api = "0.0.0"` becomes `api = "0.1.0"`, the pack API's new version.

Files are changed as text. A file not of format 0.17.0 is left alone.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

OLD, NEW = "0.17.0", "0.18.0"
GRAMMAR = re.compile(r'^grammar = "([a-z][a-z0-9_]*)"$', re.MULTILINE)


def migrate(path: Path) -> str | None:
    """The file's new text, or None if it isn't one to change."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        old = f"---\nformat: {OLD}\n"
        return f"---\nformat: {NEW}\n" + text.removeprefix(old) if text.startswith(old) else None
    if path.suffix not in (".toml", ".lock") or f'format = "{OLD}"' not in text.split("\n"):
        return None
    text = text.replace(f'format = "{OLD}"', f'format = "{NEW}"', 1)
    if path.name == "domains.toml":
        text = GRAMMAR.sub(lambda m: f'grammars = [\n  "{m.group(1)}",\n]', text)
    if path.name == "pack.toml":
        text = re.sub(r'^api = "0\.0\.0"$', 'api = "0.1.0"', text, flags=re.MULTILINE)
    return text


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
