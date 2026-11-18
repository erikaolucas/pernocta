"""The format version (ADR 0035): the version of record-format.md that every file in
pernocta's format names, as `format`, and the only one this pernocta reads.

Until compatibility between versions is decided, a file with no version, or any other
version, older or newer, is not read. Every change to the format raises the minor version.
"""

from __future__ import annotations

VERSION = "0.18.0"
LINE = f'format = "{VERSION}"\n'  # in TOML files, after the header and a blank line


def problem(value: object) -> str | None:
    """Why a file whose `format` is `value` (None: it has none) isn't read, or None."""
    if value is None:
        return f"no format version: this pernocta reads only format {VERSION} (ADR 0035)"
    if value != VERSION or not isinstance(value, str):
        return f"format {value}: this pernocta reads only format {VERSION} (ADR 0035)"
    return None
