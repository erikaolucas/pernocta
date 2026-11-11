"""Record identifiers (ADR 0003): a type prefix and 8 Crockford base32 characters."""

from __future__ import annotations

import random
import re
import secrets
from collections.abc import Container
from typing import Literal

Prefix = Literal["E", "P", "C", "R", "V", "I", "T"]

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
LENGTH = 8
ID_PATTERN = re.compile(r"^([EPCRVIT])-([0-9A-HJKMNP-TV-Z]{8})$")

# Crockford aliases accepted on input: O reads as 0, I and L read as 1.
_ALIASES = str.maketrans({"O": "0", "I": "1", "L": "1"})


class IdError(ValueError):
    """Text that isn't a valid pernocta ID."""


def new_id(
    prefix: Prefix, taken: Container[str] = frozenset(), rng: random.Random | None = None
) -> str:
    """A fresh ID, never one in `taken`. Pass a seeded `rng` for reproducible tests."""
    choice = rng.choice if rng is not None else secrets.choice
    while True:
        candidate = f"{prefix}-" + "".join(choice(ALPHABET) for _ in range(LENGTH))
        if candidate not in taken:
            return candidate


def normalize_id(text: str) -> str:
    """The canonical form of an ID typed by a person: upper case, aliases resolved."""
    head, separator, body = text.strip().partition("-")
    candidate = f"{head.upper()}-{body.upper().translate(_ALIASES)}"
    if not separator or not ID_PATTERN.match(candidate):
        raise IdError(f"not a pernocta ID: {text!r}")
    return candidate


def is_id(text: str, prefix: Prefix | None = None) -> bool:
    """Whether `text` is a canonical ID (with the given prefix, if any)."""
    match = ID_PATTERN.match(text)
    return match is not None and (prefix is None or match.group(1) == prefix)
