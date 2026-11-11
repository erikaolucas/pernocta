"""Field codecs: one place that parses, emits and describes (as JSON Schema) each kind of value.

A codec's `parse` raises ValueError with a readable message; the caller adds the location.
`emit` returns either inline TOML text, or a list of rendered items for a multi-line array
(rule C8).
"""

from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, cast

from pernocta.model.records import ALL_PHASES, AttrValue, Interval, NameSet
from pernocta.store import toml_text

Emitted = str | list[str]
JsonSchema = dict[str, Any]


def describe(raw: object) -> str:
    """How a parsed TOML value reads in an error message."""
    match raw:
        case bool():
            return "a boolean"
        case int():
            return "an integer"
        case float():
            return "a float"
        case str():
            return "a string"
        case list():
            return "an array"
        case dict():
            return "a table"
        case _:
            return type(raw).__name__


class Codec[T](ABC):
    @abstractmethod
    def parse(self, raw: object) -> T: ...

    @abstractmethod
    def emit(self, value: T) -> Emitted: ...

    @abstractmethod
    def json_schema(self) -> JsonSchema: ...

    def is_default(self, value: T) -> bool:
        """Extra default test, beyond equality with the field's declared default."""
        return False


class Text(Codec[str]):
    """A non-empty string, optionally matching a pattern and passing a check."""

    def __init__(
        self,
        pattern: str | None = None,
        what: str = "a string",
        check: Callable[[str], str | None] | None = None,
    ) -> None:
        self.pattern = pattern
        self.what = what
        self.check = check
        self._compiled = None if pattern is None else re.compile(pattern)

    def parse(self, raw: object) -> str:
        if not isinstance(raw, str):
            raise ValueError(f"expected {self.what}, got {describe(raw)}")
        if raw == "":
            raise ValueError(f"expected {self.what}, got an empty string")
        if self._compiled is not None and not self._compiled.fullmatch(raw):
            raise ValueError(f"expected {self.what}, got {raw!r}")
        if self.check is not None and (message := self.check(raw)) is not None:
            raise ValueError(message)
        return raw

    def emit(self, value: str) -> Emitted:
        return toml_text.string(value)

    def json_schema(self) -> JsonSchema:
        schema: JsonSchema = {"type": "string", "minLength": 1, "description": self.what}
        if self.pattern is not None:
            schema["pattern"] = f"^(?:{self.pattern})$"
        return schema


class Choice(Codec[str]):
    def __init__(self, *values: str) -> None:
        self.values = values

    def parse(self, raw: object) -> str:
        if raw not in self.values:
            allowed = ", ".join(repr(v) for v in self.values)
            raise ValueError(f"expected one of {allowed}, got {raw!r}")
        return cast(str, raw)

    def emit(self, value: str) -> Emitted:
        return toml_text.string(value)

    def json_schema(self) -> JsonSchema:
        return {"enum": list(self.values)}


class Boolean(Codec[bool]):
    def parse(self, raw: object) -> bool:
        if not isinstance(raw, bool):
            raise ValueError(f"expected a boolean, got {describe(raw)}")
        return raw

    def emit(self, value: bool) -> Emitted:
        return toml_text.boolean(value)

    def json_schema(self) -> JsonSchema:
        return {"type": "boolean"}


class Integer(Codec[int]):
    def __init__(self, minimum: int | None = None) -> None:
        self.minimum = minimum

    def parse(self, raw: object) -> int:
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError(f"expected an integer, got {describe(raw)}")
        if self.minimum is not None and raw < self.minimum:
            raise ValueError(f"expected an integer of at least {self.minimum}, got {raw}")
        return raw

    def emit(self, value: int) -> Emitted:
        return toml_text.integer(value)

    def json_schema(self) -> JsonSchema:
        if self.minimum is None:
            return {"type": "integer"}
        return {"type": "integer", "minimum": self.minimum}


BASIS = Choice("open", "external")


class IntervalCodec(Codec[Interval]):
    """record-format §2.3: `{ exact }`, or `{ must, may }`, plus an optional `basis`."""

    def __init__(self, what: str = "a value", bound: Text | None = None) -> None:
        """`bound` parses each bound value; by default any non-empty string."""
        self.what = what
        self._bound = bound or Text(what=what)

    def parse(self, raw: object) -> Interval:
        if not isinstance(raw, dict):
            raise ValueError(f"expected an interval table, got {describe(raw)}")
        table = cast(dict[str, object], raw)
        unknown = sorted(set(table) - {"exact", "must", "may", "basis"})
        if unknown:
            raise ValueError(f"unknown interval key(s): {', '.join(unknown)}")
        if "exact" in table and ("must" in table or "may" in table):
            raise ValueError("`exact` cannot be combined with `must` or `may`")
        basis = None if "basis" not in table else BASIS.parse(table["basis"])
        if "exact" in table:
            value = self._bound.parse(table["exact"])
            return Interval(must=value, may=value, basis=cast(Any, basis))
        must = None if "must" not in table else self._bound.parse(table["must"])
        may = None if "may" not in table else self._bound.parse(table["may"])
        return Interval(must=must, may=may, basis=cast(Any, basis))

    def emit(self, value: Interval) -> Emitted:
        pairs: list[tuple[str, str]] = []
        if value.exact is not None:
            pairs.append(("exact", toml_text.string(value.exact)))
        else:
            if value.must is not None:
                pairs.append(("must", toml_text.string(value.must)))
            if value.may is not None:
                pairs.append(("may", toml_text.string(value.may)))
        if value.basis is not None:
            pairs.append(("basis", toml_text.string(value.basis)))
        return toml_text.inline_table(pairs)

    def is_default(self, value: Interval) -> bool:
        return value.is_top

    def json_schema(self) -> JsonSchema:
        bound = self._bound.json_schema()
        return {
            "type": "object",
            "description": f"an interval of {self.what}",
            "properties": {
                "exact": bound,
                "must": bound,
                "may": bound,
                "basis": BASIS.json_schema(),
            },
            "additionalProperties": False,
            "not": {"anyOf": [{"required": ["exact", "must"]}, {"required": ["exact", "may"]}]},
        }


class NameSetCodec(Codec[NameSet]):
    """ADR 0015 §2: an interval of sets of names, written like an interval with arrays,
    `{ exact = ["data", "trigger"] }` or `{ must = [...], may = [...] }`, sorted."""

    def __init__(self, name: Text, what: str = "names") -> None:
        self.what = what
        self._name = name

    def _names(self, raw: object) -> frozenset[str]:
        return frozenset(_parse_items(self._name, raw))

    def parse(self, raw: object) -> NameSet:
        if not isinstance(raw, dict):
            raise ValueError(f"expected an interval table of {self.what}, got {describe(raw)}")
        table = cast(dict[str, object], raw)
        unknown = sorted(set(table) - {"exact", "must", "may", "basis"})
        if unknown:
            raise ValueError(f"unknown interval key(s): {', '.join(unknown)}")
        if "exact" in table and ("must" in table or "may" in table):
            raise ValueError("`exact` cannot be combined with `must` or `may`")
        basis = None if "basis" not in table else BASIS.parse(table["basis"])
        if "exact" in table:
            names = self._names(table["exact"])
            return NameSet(names, names, cast(Any, basis))
        must = frozenset[str]() if "must" not in table else self._names(table["must"])
        may = None if "may" not in table else self._names(table["may"])
        if may is not None and not must <= may:
            raise ValueError(f"`must` names {sorted(must - may)} that `may` doesn't")
        return NameSet(must, may, cast(Any, basis))

    def _array(self, names: frozenset[str]) -> str:
        return toml_text.inline_array(sorted(toml_text.string(n) for n in names))

    def emit(self, value: NameSet) -> Emitted:
        pairs: list[tuple[str, str]] = []
        if value.exact is not None:
            pairs.append(("exact", self._array(value.exact)))
        else:
            if value.must:
                pairs.append(("must", self._array(value.must)))
            if value.may is not None:
                pairs.append(("may", self._array(value.may)))
        if value.basis is not None:
            pairs.append(("basis", toml_text.string(value.basis)))
        return toml_text.inline_table(pairs)

    def is_default(self, value: NameSet) -> bool:
        return value.is_top

    def json_schema(self) -> JsonSchema:
        names = {"type": "array", "items": self._name.json_schema(), "uniqueItems": True}
        return {
            "type": "object",
            "description": f"an interval of sets of {self.what}",
            "properties": {
                "exact": names,
                "must": names,
                "may": names,
                "basis": BASIS.json_schema(),
            },
            "additionalProperties": False,
            "not": {"anyOf": [{"required": ["exact", "must"]}, {"required": ["exact", "may"]}]},
        }


class SetOf(Codec[frozenset[Any]]):
    """An array whose order carries no meaning (C9: written sorted by emitted text).

    Duplicates collapse on load; the file is then reported as non-canonical.

    Usually an empty set is the field's default and is omitted. With `empty_is_default`
    False, the empty set means something of its own (`affected_by = []`: affected by
    nothing) and is written out.
    """

    def __init__(self, item: Codec[Any], empty_is_default: bool = True) -> None:
        self.item = item
        self.empty_is_default = empty_is_default

    def parse(self, raw: object) -> frozenset[Any]:
        return frozenset(_parse_items(self.item, raw))

    def emit(self, value: frozenset[Any]) -> Emitted:
        return sorted(_inline(self.item.emit(element)) for element in value)

    def is_default(self, value: frozenset[Any]) -> bool:
        return self.empty_is_default and not value

    def json_schema(self) -> JsonSchema:
        return {"type": "array", "items": self.item.json_schema(), "uniqueItems": True}


class PhaseSet(SetOf):
    """Phases: empty and all three both mean "all phases"; both are written as absent."""

    def __init__(self) -> None:
        super().__init__(PHASE)

    def is_default(self, value: frozenset[Any]) -> bool:
        return not value or value == ALL_PHASES


class ListOf(Codec[tuple[Any, ...]]):
    """An array whose order matters."""

    def __init__(self, item: Codec[Any]) -> None:
        self.item = item

    def parse(self, raw: object) -> tuple[Any, ...]:
        return tuple(_parse_items(self.item, raw))

    def emit(self, value: tuple[Any, ...]) -> Emitted:
        return [_inline(self.item.emit(element)) for element in value]

    def is_default(self, value: tuple[Any, ...]) -> bool:
        return not value

    def json_schema(self) -> JsonSchema:
        return {"type": "array", "items": self.item.json_schema()}


class AttrValueCodec(Codec[AttrValue]):
    """`attrs.*` values: a string, integer, float, boolean or interval (meaning from packs)."""

    _interval = IntervalCodec()

    def parse(self, raw: object) -> AttrValue:
        match raw:
            case bool() | int() | str():
                if raw == "":
                    raise ValueError("expected a non-empty string")
                return raw
            case float():
                if not math.isfinite(raw):
                    raise ValueError("floats must be finite")
                return raw
            case dict():
                return self._interval.parse(cast(dict[str, object], raw))
            case _:
                raise ValueError(f"expected a scalar or an interval, got {describe(raw)}")

    def emit(self, value: AttrValue) -> Emitted:
        match value:
            case bool():
                return toml_text.boolean(value)
            case int():
                return toml_text.integer(value)
            case float():
                return toml_text.floating(value)
            case str():
                return toml_text.string(value)
            case Interval():
                return self._interval.emit(value)

    def is_default(self, value: AttrValue) -> bool:
        return isinstance(value, Interval) and value.is_top

    def json_schema(self) -> JsonSchema:
        return {
            "anyOf": [
                {"type": "string", "minLength": 1},
                {"type": "number"},
                {"type": "boolean"},
                self._interval.json_schema(),
            ]
        }


# Fields earlier record-format revisions had, and what replaced them.
RETIRED_FIELDS = {
    "parents": (
        "`parents` became `parent`, one element: containment is a tree "
        "(record-format revision 13, ADR 0026)"
    ),
    "root": "`root` became `instance`, a T- record (record-format revision 13, ADR 0026)",
    "transient": (
        "`transient` was removed: instances are records, never drawn "
        "(record-format revision 13, ADR 0026)"
    ),
    "boxes": "`boxes` was removed: views keep no positions (record-format revision 14, ADR 0027)",
    "instances": "`instances` was removed from views (record-format revision 14, ADR 0027)",
}


@dataclass(frozen=True)
class FieldSpec:
    """One field of a record or inline table, in canonical order."""

    key: str
    codec: Codec[Any]
    required: bool = False
    default: object = None
    attr: str | None = None  # Python attribute name, when it differs from the key

    @property
    def attribute(self) -> str:
        return self.attr or self.key

    def omitted(self, value: object) -> bool:
        return not self.required and (value == self.default or self.codec.is_default(value))


@dataclass(frozen=True)
class DottedSpec:
    """A table written as dotted keys (`carries.<message>`, `attrs.<key>`), sorted by key."""

    key: str
    codec: Codec[Any]
    key_check: Callable[[str], str | None] | None = None


def parse_fields(
    raw: Mapping[str, object], fields: tuple[FieldSpec, ...], dotted: tuple[DottedSpec, ...] = ()
) -> tuple[dict[str, Any], list[tuple[str | None, str]]]:
    """Parse a table into constructor arguments. Returns (kwargs, [(field, message), …])."""
    kwargs: dict[str, Any] = {}
    errors: list[tuple[str | None, str]] = []
    known = {f.key for f in fields} | {d.key for d in dotted}
    for unknown in sorted(set(raw) - known):
        errors.append((unknown, RETIRED_FIELDS.get(unknown, "unknown field")))
    for spec in fields:
        if spec.key not in raw:
            if spec.required:
                errors.append((spec.key, "required field is missing"))
            continue
        try:
            kwargs[spec.attribute] = spec.codec.parse(raw[spec.key])
        except ValueError as error:
            errors.append((spec.key, str(error)))
    for spec in dotted:
        if spec.key not in raw:
            continue
        table = raw[spec.key]
        if not isinstance(table, dict):
            errors.append((spec.key, f"expected a table, got {describe(table)}"))
            continue
        values: dict[str, Any] = {}
        for name, value in cast(dict[str, object], table).items():
            where = f"{spec.key}.{name}"
            if spec.key_check is not None and (message := spec.key_check(name)) is not None:
                errors.append((where, message))
                continue
            try:
                values[name] = spec.codec.parse(value)
            except ValueError as error:
                errors.append((where, str(error)))
        kwargs[spec.key] = values
    return kwargs, errors


def emit_field_lines(
    record: object, fields: tuple[FieldSpec, ...], dotted: tuple[DottedSpec, ...]
) -> list[str]:
    """Rules C4 and C8: fields in order, one per line; arrays multi-line; dotted tables last."""
    lines: list[str] = []
    for spec in fields:
        value = getattr(record, spec.attribute)
        if spec.omitted(value):
            continue
        emitted = spec.codec.emit(value)
        if isinstance(emitted, list) and not emitted:
            lines.append(f"{toml_text.key(spec.key)} = []")
        elif isinstance(emitted, list):
            lines.append(f"{toml_text.key(spec.key)} = [")
            lines.extend(f"  {item}," for item in emitted)
            lines.append("]")
        else:
            lines.append(f"{toml_text.key(spec.key)} = {emitted}")
    for spec in dotted:
        table = cast(Mapping[str, Any], getattr(record, spec.key))
        for name in sorted(table):
            value = table[name]
            if spec.codec.is_default(value):
                continue
            emitted = spec.codec.emit(value)
            dotted_key = f"{toml_text.key(spec.key)}.{toml_text.key(name)}"
            if isinstance(emitted, list) and not emitted:
                lines.append(f"{dotted_key} = []")
            elif isinstance(emitted, list):
                lines.append(f"{dotted_key} = [")
                lines.extend(f"  {item}," for item in emitted)
                lines.append("]")
            else:
                lines.append(f"{dotted_key} = {emitted}")
    return lines


class InlineRecord(Codec[Any]):
    """A small record written as one inline table (template entries, view positions)."""

    def __init__(self, cls: type[Any], fields: tuple[FieldSpec, ...], what: str) -> None:
        self.cls = cls
        self.fields = fields
        self.what = what

    def parse(self, raw: object) -> Any:
        if not isinstance(raw, dict):
            raise ValueError(f"expected {self.what} as an inline table, got {describe(raw)}")
        kwargs, errors = parse_fields(cast(dict[str, object], raw), self.fields)
        if errors:
            raise ValueError(
                "; ".join(f"{key}: {message}" if key else message for key, message in errors)
            )
        return self.cls(**kwargs)

    def emit(self, value: Any) -> Emitted:
        pairs: list[tuple[str, str]] = []
        for spec in self.fields:
            field_value = getattr(value, spec.attribute)
            if not spec.omitted(field_value):
                emitted = spec.codec.emit(field_value)
                text = toml_text.inline_array(emitted) if isinstance(emitted, list) else emitted
                pairs.append((spec.key, text))
        return toml_text.inline_table(pairs)

    def is_default(self, value: Any) -> bool:
        """A table with nothing in it says nothing: `message.query = {}` is not written."""
        return all(spec.omitted(getattr(value, spec.attribute)) for spec in self.fields)

    def json_schema(self) -> JsonSchema:
        return {
            "type": "object",
            "description": self.what,
            "properties": {f.key: f.codec.json_schema() for f in self.fields},
            "required": [f.key for f in self.fields if f.required],
            "additionalProperties": False,
        }


def _parse_items(item: Codec[Any], raw: object) -> list[Any]:
    """Parse every array item, reporting all bad items at once (1-based positions)."""
    if not isinstance(raw, list):
        raise ValueError(f"expected an array, got {describe(raw)}")
    values: list[Any] = []
    errors: list[str] = []
    for position, element in enumerate(cast(list[object], raw), start=1):
        try:
            values.append(item.parse(element))
        except ValueError as error:
            errors.append(f"item {position}: {error}")
    if errors:
        raise ValueError("; ".join(errors))
    return values


def _inline(emitted: Emitted) -> str:
    if isinstance(emitted, list):
        raise TypeError("arrays cannot be nested inside inline values")
    return emitted


PHASE = Choice("build", "load", "run")
