"""The API's operations over HTTP (ADR 0023 §2): each one's parameters, checked and turned
into the session method's arguments."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, cast

from pernocta.api.errors import UsageError
from pernocta.api.results import Result
from pernocta.api.session import Actor, Session

type Check = Callable[[str, object], object]  # a parameter's name and value, to its argument


@dataclass(frozen=True)
class Operation:
    method: str  # the session's
    required: Mapping[str, Check]
    optional: Mapping[str, Check]
    writes: bool = False  # takes the server's actor

    def call(self, session: Session, params: Mapping[str, object], actor: Actor) -> Result:
        known = {*self.required, *self.optional}
        unknown = sorted(set(params) - known)
        if unknown:
            takes = ", ".join(sorted(known)) or "no parameters"
            raise UsageError(f"{self.method} takes {takes}, not {', '.join(unknown)}")
        missing = sorted(set(self.required) - set(params))
        if missing:
            raise UsageError(f"{self.method} needs {', '.join(missing)}")
        checks = {**self.required, **self.optional}
        arguments = {name: checks[name](name, value) for name, value in params.items()}
        if self.writes:
            arguments["actor"] = actor
        return cast(Result, getattr(session, self.method)(**arguments))


def _text(name: str, value: object) -> str:
    if not isinstance(value, str):
        raise UsageError(f"{name} is a string")
    return value


def _maybe_text(name: str, value: object) -> str | None:
    return None if value is None else _text(name, value)


def _number(name: str, value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise UsageError(f"{name} is an integer")
    return value


def _flag(name: str, value: object) -> bool:
    if not isinstance(value, bool):
        raise UsageError(f"{name} is true or false")
    return value


def _texts(name: str, value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in cast(list[Any], value)):
        raise UsageError(f"{name} is a list of strings")
    return cast(list[str], value)


def _maybe_texts(name: str, value: object) -> list[str] | None:
    return None if value is None else _texts(name, value)


def _object(name: str, value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise UsageError(f"{name} is an object")
    return cast(dict[str, object], value)


def _names(name: str, value: object) -> dict[str, str]:
    found = _object(name, value)
    if not all(isinstance(v, str) for v in found.values()):
        raise UsageError(f"{name} maps strings to strings")
    return cast(dict[str, str], found)


def _point(name: str, value: object) -> tuple[int, int]:
    if not isinstance(value, list) or len(cast(list[Any], value)) != 2:
        raise UsageError(f"{name} is a point, [x, y]")
    x, y = cast(list[object], value)
    return _number(name, x), _number(name, y)


def _maybe_point(name: str, value: object) -> tuple[int, int] | None:
    return None if value is None else _point(name, value)


def _moves(name: str, value: object) -> dict[str, tuple[int, int]]:
    return {key: _point(f"{name}.{key}", v) for key, v in _object(name, value).items()}


def _mode(name: str, value: object) -> str | None:
    if value not in (None, "centered", "focused"):
        raise UsageError(f"{name} is centered or focused")
    return cast(str | None, value)


OPERATIONS: Mapping[str, Operation] = {
    "check": Operation("check", {}, {"refs": _texts, "select": _texts, "ignore": _texts}),
    "get": Operation("get", {"ref": _text}, {"depth": _number}),
    "list": Operation(
        "list",
        {"record_type": _text},
        {"context": _text, "cursor": _maybe_text, "limit": _number},
    ),
    "resolve": Operation("resolve", {"ref": _text}, {}),
    "scene": Operation("scene", {"view": _text}, {"mode": _mode, "reveal": _texts}),
    "enter": Operation("enter", {}, {"ref": _maybe_text}, writes=True),
    "place": Operation("place", {"view": _text, "moves": _moves}, {"mode": _mode}, writes=True),
    "follow": Operation("follow", {"view": _text, "refs": _texts}, {}),
    "layout": Operation("layout", {"view": _text}, {"scope": _maybe_texts}, writes=True),
    "create": Operation(
        "create",
        {"record_type": _text, "fields": _object},
        {"context": _text, "view": _maybe_text, "at": _maybe_point},
        writes=True,
    ),
    "update": Operation("update", {"ref": _text}, {"set": _object, "unset": _texts}, writes=True),
    "remove": Operation("remove", {"ref": _text}, {}, writes=True),
    "use_template": Operation(
        "use_template",
        {"template": _text, "name": _text},
        {"parents": _texts, "assign": _names, "copy": _flag, "context": _text},
        writes=True,
    ),
    "new_requirement": Operation(
        "new_requirement",
        {"title": _text, "kind": _text},
        {"parent": _maybe_text},
        writes=True,
    ),
    "read_resource": Operation("read_resource", {"uri": _text}, {"media_type": _maybe_text}),
    "revision": Operation("revision", {}, {}),
    "changes": Operation("changes", {"since": _number}, {}),
}
