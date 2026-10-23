"""Name grammars (record-format §2.1)."""

from __future__ import annotations

import re

# Record names: elements, ports, views.
SNAKE_NAME = r"[a-z][a-z0-9]*(_[a-z0-9]+)*"

# Registry names: dot-separated snake_case segments, owner first (`python.call`).
_SEGMENT = r"[a-z][a-z0-9_]*"
REGISTRY_NAME = rf"{_SEGMENT}(\.{_SEGMENT})*"

_SNAKE = re.compile(SNAKE_NAME)
_REGISTRY = re.compile(REGISTRY_NAME)


def is_snake_name(text: str) -> bool:
    return _SNAKE.fullmatch(text) is not None


def is_registry_name(text: str) -> bool:
    return _REGISTRY.fullmatch(text) is not None


def owner_of(name: str) -> str:
    """The owner of a registry name: its first segment (`python.call` → `python`)."""
    return name.split(".", 1)[0]
