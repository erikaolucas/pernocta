"""Canonical TOML scalars (record-format §5, rules C5–C7 and C10)."""

from __future__ import annotations

import math
import re

_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
_SHORT_ESCAPES = {
    "\b": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\f": "\\f",
    "\r": "\\r",
    '"': '\\"',
    "\\": "\\\\",
}


def _is_control(character: str) -> bool:
    code = ord(character)
    return code < 0x20 or code == 0x7F


def basic_string(value: str) -> str:
    out: list[str] = []
    for character in value:
        if character in _SHORT_ESCAPES:
            out.append(_SHORT_ESCAPES[character])
        elif _is_control(character):
            out.append(f"\\u{ord(character):04X}")
        else:
            out.append(character)
    return '"' + "".join(out) + '"'


def string(value: str) -> str:
    """C6: a literal string when that avoids escapes, otherwise a basic string."""
    if '"' in value and "'" not in value and not any(_is_control(c) for c in value):
        return f"'{value}'"
    return basic_string(value)


def key(name: str) -> str:
    """C5: bare where possible, otherwise basic-quoted."""
    return name if _BARE_KEY.fullmatch(name) else basic_string(name)


def integer(value: int) -> str:
    return str(value)


def floating(value: float) -> str:
    if not math.isfinite(value):
        raise ValueError(f"floats must be finite, got {value!r}")
    return repr(value)


def boolean(value: bool) -> str:
    return "true" if value else "false"


def inline_array(items: list[str]) -> str:
    """An array inside an inline table, where it can't be multi-line: `["a", "b"]`."""
    return "[" + ", ".join(items) + "]"


def inline_table(pairs: list[tuple[str, str]]) -> str:
    """C10: `{ k = v, k2 = v2 }`."""
    return "{ " + ", ".join(f"{key(k)} = {v}" for k, v in pairs) + " }"
