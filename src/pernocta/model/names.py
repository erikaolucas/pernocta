"""Name grammars (record-format §2.1)."""

from __future__ import annotations

import re

# Record names: elements, ports, views.
SNAKE_NAME = r"[a-z][a-z0-9]*(_[a-z0-9]+)*"

# Registry names: dot-separated snake_case segments, owner first (`python.call`).
_SEGMENT = r"[a-z][a-z0-9_]*"
REGISTRY_NAME = rf"{_SEGMENT}(\.{_SEGMENT})*"

# Protocol values may carry a version range after "@" (no whitespace).
VERSIONED_REGISTRY_NAME = rf"{REGISTRY_NAME}(@[^\s@]+)?"

_SNAKE = re.compile(SNAKE_NAME)
_REGISTRY = re.compile(REGISTRY_NAME)
_VERSIONED = re.compile(VERSIONED_REGISTRY_NAME)


def is_snake_name(text: str) -> bool:
    return _SNAKE.fullmatch(text) is not None


def is_registry_name(text: str) -> bool:
    return _REGISTRY.fullmatch(text) is not None


def is_versioned_registry_name(text: str) -> bool:
    return _VERSIONED.fullmatch(text) is not None


def owner_of(name: str) -> str:
    """The owner of a registry name: its first segment (`python.call@>=3.12` → `python`)."""
    return split_version(name)[0].split(".", 1)[0]


def split_version(text: str) -> tuple[str, str | None]:
    """`python.call@>=3.12` → (`python.call`, `>=3.12`); no version → (`text`, None)."""
    base, separator, version = text.partition("@")
    return base, (version if separator else None)
