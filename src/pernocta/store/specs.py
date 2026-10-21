"""Record specifications (record-format §3): the single source for loading, writing and schemas."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pernocta.model import names
from pernocta.model.records import (
    CAPABILITIES,
    TOP,
    AttrDecl,
    Connection,
    DomainDef,
    Element,
    Isolation,
    Kind,
    Message,
    Phase,
    Port,
    Position,
    Protocol,
    TypeDef,
    View,
)
from pernocta.store.codecs import (
    PHASE,
    AttrValueCodec,
    Boolean,
    Choice,
    DottedSpec,
    FieldSpec,
    InlineRecord,
    Integer,
    IntervalCodec,
    ListOf,
    PhaseSet,
    SetOf,
    Text,
)
from pernocta.types.parser import TypeSyntaxError, parse_type
from pernocta.vocabulary import CONNECTION_KINDS, ISOLATION_KINDS, UNIT, UNKNOWN, UNMODELLED


def _id(prefix: str) -> Text:
    return Text(pattern=rf"{prefix}-[0-9A-HJKMNP-TV-Z]{{8}}", what=f"a {prefix}- ID")


SNAKE = Text(pattern=names.SNAKE_NAME, what="a snake_case name")
REGISTRY = Text(pattern=names.REGISTRY_NAME, what="a registry name")
VERSIONED = Text(
    pattern=names.VERSIONED_REGISTRY_NAME, what="a registry name, optionally with @version"
)


def _versioned(name: str) -> str | None:
    if names.split_version(name)[1] is None:
        return f"protocol definitions must include @<version>: {name!r}"
    return None


def _check_binding(text: str) -> str | None:
    scheme, separator, value = text.partition(":")
    if not separator or not value:
        return f"expected `<scheme>:<value>`, got {text!r}"
    if not names.is_registry_name(scheme):
        return f"binding scheme must be `path` or a domain name, got {scheme!r}"
    if scheme == "path":
        segments = value.split("/")
        if value.startswith("/") or any(s in ("", ".", "..") for s in segments):
            return f"path globs are relative, with no empty, '.' or '..' segments: {value!r}"
    return None


def _check_dotted_key(name: str) -> str | None:
    return None if names.is_registry_name(name) else f"expected a registry name, got {name!r}"


def _check_type(text: str) -> str | None:
    try:
        parse_type(text)
    except TypeSyntaxError as error:
        return f"not a type expression: {error}"
    return None


def _check_owned_path(text: str) -> str | None:
    segments = text.split("/")
    if text.startswith("/") or any(s in ("", ".", "..") for s in segments):
        return f"paths are relative, with no empty, '.' or '..' segments: {text!r}"
    return None


BINDING = Text(what="a binding", check=_check_binding)
TYPES = Text(what="a type expression", check=_check_type)
ICON = Text(pattern=r"[^\\]+\.svg", what="a path to an .svg file", check=_check_owned_path)
DESCRIPTION = Text(what="a description")
CONNECTION_KIND = Choice(*CONNECTION_KINDS)  # ADR 0013
DIRECTION = Choice("produces", "consumes")
AFFECTING = Text(
    pattern=rf"P-[0-9A-HJKMNP-TV-Z]{{8}}|{UNMODELLED}", what=f"a P- ID or {UNMODELLED!r}"
)
ELEMENT_OR_PORT = Text(pattern=r"[EP]-[0-9A-HJKMNP-TV-Z]{8}", what="an E- or P- ID")
REQUIREMENT_REF = Text(
    pattern=r"R-[0-9A-HJKMNP-TV-Z]{8}(#[^\s#]+)?", what="a requirement reference"
)

MESSAGE = InlineRecord(
    Message,
    (
        FieldSpec("name", REGISTRY, required=True),
        FieldSpec("from", REGISTRY, required=True, attr="from_role"),
        FieldSpec("to", REGISTRY, required=True, attr="to_role"),
        FieldSpec("kind", CONNECTION_KIND, default=UNKNOWN),
        FieldSpec("sync", Boolean(), required=True),
        FieldSpec("type", TYPES, required=True),
    ),
    what="a protocol message",
)

POSITION = InlineRecord(
    Position,
    (
        FieldSpec("element", _id("E"), required=True),
        FieldSpec("x", Integer(), required=True),
        FieldSpec("y", Integer(), required=True),
    ),
    what="a view position",
)


@dataclass(frozen=True)
class RecordSpec:
    type: str  # the TOML array-of-tables name, e.g. "element"
    stem: str  # the file name without .toml, e.g. "elements"
    cls: type[Any]
    key: str  # attribute holding the record's key ("id" or "name")
    id_prefix: str | None  # for ID-keyed records
    fields: tuple[FieldSpec, ...]
    dotted: tuple[DottedSpec, ...] = ()
    validate: Callable[[Any], str | None] | None = None  # cross-field rule
    # Definitions in a registry namespace: the key must belong to the file's owner, the
    # project (`custom`) or a pack (ADR 0014 §3).
    owned: bool = False


def _one_of_refines_or_definition(record: TypeDef) -> str | None:
    if (record.refines is None) == (record.definition is None):
        return "a type has exactly one of `refines` (abstract) or `definition` (alias)"
    return None


PROTOCOLS = IntervalCodec(what="protocols", bound=VERSIONED)
ROLES = IntervalCodec(what="role names", bound=REGISTRY)
TYPE_INTERVAL = IntervalCodec(what="types", bound=TYPES)
VERSIONS = IntervalCodec(
    what="versions",
    bound=Text(pattern=rf"{names.REGISTRY_NAME}:\S.*", what="a version value `<scheme>:<range>`"),
)
ATTRS = DottedSpec("attrs", AttrValueCodec())
ATTR_DECL = InlineRecord(
    AttrDecl,
    (
        FieldSpec("type", TYPES, required=True),
        FieldSpec("default", AttrValueCodec()),
    ),
    what="an attribute declaration",
)

ELEMENT = RecordSpec(
    type="element",
    stem="elements",
    cls=Element,
    key="id",
    id_prefix="E",
    fields=(
        FieldSpec("id", _id("E"), required=True),
        FieldSpec("kind", REGISTRY, default=UNIT),
        FieldSpec("name", SNAKE, required=True),
        FieldSpec("parent", _id("E")),
        FieldSpec("language", REGISTRY),
        FieldSpec("language_version", VERSIONS, default=TOP),
        FieldSpec("version", VERSIONS, default=TOP),
        FieldSpec("phases", PhaseSet(), default=frozenset[Phase]()),
        FieldSpec("binds", SetOf(BINDING), default=frozenset[str]()),
        FieldSpec("satisfies", SetOf(REQUIREMENT_REF), default=frozenset[str]()),
    ),
    dotted=(ATTRS,),
)

PORT = RecordSpec(
    type="port",
    stem="ports",
    cls=Port,
    key="id",
    id_prefix="P",
    fields=(
        FieldSpec("id", _id("P"), required=True),
        FieldSpec("element", _id("E"), required=True),
        FieldSpec("name", SNAKE, required=True),
        FieldSpec("direction", DIRECTION, required=True),
        FieldSpec("kind", CONNECTION_KIND, default=UNKNOWN),
        FieldSpec("protocol", PROTOCOLS, default=TOP),
        FieldSpec("role", ROLES, default=TOP),
        FieldSpec("type", TYPE_INTERVAL, default=TOP),
        FieldSpec("affected_by", SetOf(AFFECTING, empty_is_default=False)),
    ),
    dotted=(ATTRS,),
)

CONNECTION = RecordSpec(
    type="connection",
    stem="connections",
    cls=Connection,
    key="id",
    id_prefix="C",
    fields=(
        FieldSpec("id", _id("C"), required=True),
        FieldSpec("from", _id("P"), required=True, attr="from_port"),
        FieldSpec("to", _id("P"), required=True, attr="to_port"),
        FieldSpec("kind", CONNECTION_KIND, default=UNKNOWN),
        FieldSpec("protocol", PROTOCOLS, default=TOP),
        FieldSpec("phase", PHASE),
    ),
    dotted=(DottedSpec("carries", TYPE_INTERVAL, key_check=_check_dotted_key), ATTRS),
)

VIEW = RecordSpec(
    type="view",
    stem="views",
    cls=View,
    key="id",
    id_prefix="V",
    fields=(
        FieldSpec("id", _id("V"), required=True),
        FieldSpec("name", SNAKE, required=True),
        FieldSpec("elements", SetOf(_id("E")), default=frozenset[str]()),
        FieldSpec("positions", SetOf(POSITION), default=frozenset[Position]()),
    ),
)

PROTOCOL = RecordSpec(
    type="protocol",
    stem="protocols",
    cls=Protocol,
    key="name",
    id_prefix=None,
    fields=(
        FieldSpec(
            "name",
            Text(pattern=names.VERSIONED_REGISTRY_NAME, what="a protocol name", check=_versioned),
            required=True,
        ),
        FieldSpec("refines", VERSIONED),
        FieldSpec("over", VERSIONED),
        FieldSpec("version_scheme", REGISTRY),
        FieldSpec("compatibility", Choice("exact", "semver", "range")),
        FieldSpec("roles", SetOf(REGISTRY), required=True),
        FieldSpec("messages", ListOf(MESSAGE), required=True),
        FieldSpec("sequence", Text(what="a message sequence")),
    ),
    owned=True,
)

KIND = RecordSpec(
    type="kind",
    stem="kinds",
    cls=Kind,
    key="name",
    id_prefix=None,
    fields=(
        FieldSpec("name", Text(pattern=names.REGISTRY_NAME, what="a kind name"), required=True),
        FieldSpec("refines", REGISTRY, required=True),
        FieldSpec("icon", ICON),
        FieldSpec("description", DESCRIPTION),
    ),
    dotted=(DottedSpec("attrs", ATTR_DECL, key_check=_check_dotted_key),),
    owned=True,
)

TYPE = RecordSpec(
    type="type",
    stem="types",
    cls=TypeDef,
    key="name",
    id_prefix=None,
    fields=(
        FieldSpec("name", Text(pattern=names.REGISTRY_NAME, what="a type name"), required=True),
        FieldSpec("refines", REGISTRY),
        FieldSpec("definition", TYPES),
    ),
    validate=_one_of_refines_or_definition,
    owned=True,
)


def _some_capability(record: DomainDef) -> str | None:
    if not record.capabilities:
        return "a domain declares at least one capability"
    if "type_source" in record.capabilities and "set" not in record.capabilities:
        return "a domain with `type_source` needs `set`: its references resolve to its values"
    return None


DOMAIN = RecordSpec(
    type="domain",
    stem="domains",
    cls=DomainDef,
    key="name",
    id_prefix=None,
    fields=(
        FieldSpec("name", Text(pattern=names.REGISTRY_NAME, what="a domain name"), required=True),
        FieldSpec("capabilities", SetOf(Choice(*CAPABILITIES)), required=True),
        FieldSpec("description", DESCRIPTION),
    ),
    validate=_some_capability,
    owned=True,
)

ISOLATION = RecordSpec(
    type="isolation",
    stem="isolations",
    cls=Isolation,
    key="id",
    id_prefix="I",
    fields=(
        FieldSpec("id", _id("I"), required=True),
        FieldSpec("from", ELEMENT_OR_PORT, required=True, attr="from_ref"),
        FieldSpec("to", ELEMENT_OR_PORT, required=True, attr="to_ref"),
        FieldSpec("kind", Choice(*ISOLATION_KINDS), required=True),
        FieldSpec("satisfies", SetOf(REQUIREMENT_REF), default=frozenset[str]()),
    ),
)

# What a project's `model/` holds, and what a pack holds (ADR 0014 §1).
MODEL_SPECS: tuple[RecordSpec, ...] = (
    ELEMENT,
    PORT,
    CONNECTION,
    VIEW,
    ISOLATION,
    PROTOCOL,
    KIND,
    TYPE,
)
PACK_SPECS: tuple[RecordSpec, ...] = (PROTOCOL, KIND, TYPE, DOMAIN)
RECORD_SPECS: tuple[RecordSpec, ...] = (*MODEL_SPECS, DOMAIN)
SPECS_BY_TYPE = {spec.type: spec for spec in RECORD_SPECS}
SPECS_BY_STEM = {spec.stem: spec for spec in RECORD_SPECS}
