"""testkit's code: toy implementations of its domains, written against the pack API only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar, cast

from pernocta.packapi import Answer, Domain, FinitePoset, KeyScheme, Registrar

# ---- testkit.int: sets of integers, as unions of inclusive ranges (`0..9;20..`)

type Span = tuple[int | None, int | None]  # None: unbounded on that side
type Ints = tuple[Span, ...]


def _low(span: Span) -> float:
    return float("-inf") if span[0] is None else span[0]


def _high(span: Span) -> float:
    return float("inf") if span[1] is None else span[1]


def _normal(spans: list[Span]) -> Ints:
    merged: list[Span] = []
    for span in sorted(spans, key=_low):
        if merged and _low(span) <= _high(merged[-1]) + 1:
            last = merged[-1]
            merged[-1] = (last[0], last[1] if _high(last) >= _high(span) else span[1])
        else:
            merged.append(span)
    return tuple(merged)


class IntRanges(Domain[Ints]):
    id = "testkit.int"

    def top(self) -> Ints:
        return ((None, None),)

    def bottom(self) -> Ints:
        return ()

    def meet(self, a: Ints, b: Ints) -> Ints:
        spans: list[Span] = []
        for x in a:
            for y in b:
                low = x[0] if _low(x) >= _low(y) else y[0]
                high = x[1] if _high(x) <= _high(y) else y[1]
                if (low if low is not None else float("-inf")) <= (
                    high if high is not None else float("inf")
                ):
                    spans.append((low, high))
        return _normal(spans)

    def join(self, a: Ints, b: Ints) -> Ints:
        return _normal([*a, *b])

    def leq(self, a: Ints, b: Ints) -> Answer:
        return Answer.YES if self.meet(a, b) == a else Answer.NO

    def is_empty(self, a: Ints) -> Answer:
        return Answer.of(not a)

    def parse(self, text: str) -> Ints:
        if text == "*":
            return self.top()
        if text == "nothing":
            return ()
        spans: list[Span] = []
        for item in text.split(";"):
            low, dots, high = item.partition("..")
            try:
                if not dots:
                    spans.append((int(low), int(low)))
                else:
                    spans.append((int(low) if low else None, int(high) if high else None))
            except ValueError:
                raise ValueError(f"not a testkit.int value: {text!r}") from None
        value = _normal(spans)
        if any(_low(s) > _high(s) for s in spans):
            raise ValueError(f"not a testkit.int value: {text!r} has an empty range")
        return value

    def render(self, value: Ints) -> str:
        if not value:
            return "nothing"
        if value == self.top():
            return "*"
        parts: list[str] = []
        for low, high in value:
            if low is not None and low == high:
                parts.append(str(low))
            else:
                parts.append(f"{'' if low is None else low}..{'' if high is None else high}")
        return ";".join(parts)

    def atoms(self, value: Ints) -> list[Ints] | None:
        members: list[int] = []
        for low, high in value:
            if low is None or high is None or len(members) + high - low >= 64:
                return None
            members.extend(range(low, high + 1))
        return [((n, n),) for n in members]


# ---- testkit.version: dotted integer versions (`1`, `1.2`, `1.2.3`)


class Dotted(KeyScheme[tuple[int, ...]]):
    def parse_key(self, text: str) -> tuple[int, ...]:
        parts = text.split(".")
        if not all(part.isdigit() for part in parts):
            raise ValueError(f"not a testkit.version: {text!r}")
        return tuple(int(part) for part in parts)

    def render_key(self, key: tuple[int, ...]) -> str:
        return ".".join(str(part) for part in key)


# ---- testkit.schema: sets of field names, read from toy JSON schema files

type Fields = frozenset[str] | None  # None: any fields


class Schemas(Domain[Fields]):
    id = "testkit.schema"

    def top(self) -> Fields:
        return None

    def bottom(self) -> Fields:
        return frozenset()

    def meet(self, a: Fields, b: Fields) -> Fields:
        if a is None:
            return b
        return a if b is None else a & b

    def join(self, a: Fields, b: Fields) -> Fields:
        return None if a is None or b is None else a | b

    def leq(self, a: Fields, b: Fields) -> Answer:
        if b is None:
            return Answer.YES
        return Answer.NO if a is None else Answer.of(a <= b)

    def is_empty(self, a: Fields) -> Answer:
        return Answer.of(a == frozenset())

    def parse(self, text: str) -> Fields:
        if text == "*":
            return None
        if not (text.startswith("[") and text.endswith("]")):
            raise ValueError(f"not a testkit.schema value: {text!r}")
        inner = text[1:-1].strip()
        return frozenset(f.strip() for f in inner.split(",")) if inner else frozenset()

    def render(self, value: Fields) -> str:
        return "*" if value is None else "[" + ",".join(sorted(value)) + "]"

    def atoms(self, value: Fields) -> list[Fields] | None:
        return None if value is None else [frozenset({name}) for name in sorted(value)]

    def implements(self, value: Fields, name: str) -> Answer:
        return Answer.of(name == "testkit.message")  # every record is a message

    def resolve(self, root: Path, path: str, fragment: str) -> Fields:
        node: object = json.loads((root / path).read_text(encoding="utf-8"))
        for key in fragment.strip("/").split("/"):
            if not isinstance(node, dict) or key not in node:
                raise LookupError(f"no {fragment} in {path}")
            node = cast(dict[str, object], node)[key]
        fields = cast(dict[str, object], node).get("fields") if isinstance(node, dict) else None
        if not isinstance(fields, list):
            raise LookupError(f"{path}#{fragment} has no field list")
        return frozenset(str(field) for field in cast(list[object], fields))


# ---- testkit.symbol: the symbols of a toy module `b`, which knows what each one is


class Symbols(FinitePoset):
    """Stands in for what a language pack learns from code: `b.x` and `b.z` are functions,
    `b.y` a variable (types.md §6)."""

    KINDS: ClassVar[dict[str, str]] = {
        "b:x": "testkit.function",
        "b:y": "testkit.variable",
        "b:z": "testkit.function",
    }

    def __init__(self) -> None:
        super().__init__("testkit.symbol", {name: [] for name in self.KINDS})

    def implements(self, value: frozenset[str], name: str) -> Answer:
        return Answer.of(bool(value) and all(self.KINDS[s] == name for s in value))


def register(pack: Registrar) -> None:
    pack.set_domain("testkit.int", IntRanges())
    pack.version_scheme("testkit.version", Dotted())
    pack.set_domain("testkit.schema", Schemas())
    pack.set_domain("testkit.symbol", Symbols())
