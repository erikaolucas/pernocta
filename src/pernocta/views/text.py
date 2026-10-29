"""How wide labels are (ADR 0024 §6): IBM Plex Sans's advance widths, read from the table
`tools/font_metrics.py` writes, so the core sizes boxes exactly as the web app draws them
(without kerning or ligatures)."""

from __future__ import annotations

import functools
import json
from importlib import resources

GRID = 8  # pixels per grid unit, at 100% (ADR 0022 §1)
FONT = "IBM Plex Sans"
LABEL_SIZE = 13  # pixels, at 100%


@functools.cache
def _table() -> tuple[int, dict[int, int], int]:
    text = (resources.files("pernocta.views") / "font.json").read_text(encoding="utf-8")
    table = json.loads(text)
    widths = {int(code): width for code, width in table["widths"].items()}
    return table["units_per_em"], widths, max(widths.values())


def label_width(label: str) -> int:
    """A label's width in grid units, rounded up; characters the font lacks count as its
    widest."""
    per_em, widths, widest = _table()
    units = sum(widths.get(ord(c), widest) for c in label)
    return -(-units * LABEL_SIZE // (per_em * GRID))
