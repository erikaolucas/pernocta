"""The advance widths the core measures labels with (ADR 0024 §6), from the web app's font.

    cd web && npm ci && cd .. && uv run python tools/font_metrics.py

Reads IBM Plex Sans from `web/node_modules` and writes `src/pernocta/views/font.json`:
each character the font maps, with its advance width in font units. Run it again when the
font's version in `web/package.json` changes, and commit the table.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "web" / "node_modules" / "@ibm" / "plex-sans"
FONT = PACKAGE / "fonts" / "complete" / "woff2" / "IBMPlexSans-Regular.woff2"
OUT = ROOT / "src" / "pernocta" / "views" / "font.json"


def main() -> int:
    if not FONT.is_file():
        print(f"no font at {FONT}: run `npm ci` in web/ first", file=sys.stderr)
        return 1
    version = json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))["version"]
    font = TTFont(FONT)
    cmap: dict[int, str] = font.getBestCmap()  # pyright: ignore[reportUnknownMemberType, reportAssignmentType]
    metrics = font["hmtx"].metrics  # pyright: ignore[reportUnknownMemberType, reportAttributeAccessIssue]
    widths = {
        str(code): int(metrics[glyph][0])  # pyright: ignore[reportUnknownArgumentType]
        for code, glyph in sorted(cmap.items())
        if code >= 0x20
    }
    table = {
        "font": "IBM Plex Sans Regular",
        "package": f"@ibm/plex-sans {version}",
        "units_per_em": int(font["head"].unitsPerEm),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportAttributeAccessIssue]
        "widths": widths,
    }
    OUT.write_text(json.dumps(table, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(widths)} characters from {table['package']} → {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
