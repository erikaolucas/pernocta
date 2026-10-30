"""Record specifications (record-format §3): the single source for loading, writing and schemas."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from pernocta.model import names
from pernocta.model.records import (
    ANY_NAMES,
    CAPABILITIES,
    LIFECYCLE,
    SHAPES,
    TOP,
    AttrDecl,
    Box,
    Connection,
    DomainDef,
    Element,
    Invariant,
    Kind,
    Phase,
    Port,
    TemplateEntry,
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
    NameSetCodec,
    PhaseSet,
    SetOf,
    Text,
)
from pernocta.types.parser import TypeSyntaxError, parse_type
from pernocta.vocabulary import KIND_SORTS, UNMODELLED


def _id(prefix: str) -> Text:
    return Text(pattern=rf"{prefix}-[0-9A-HJKMNP-TV-Z]{{8}}", what=f"a {prefix}- ID")


SNAKE = Text(pattern=names.SNAKE_NAME, what="a snake_case name")
REGISTRY = Text(pattern=names.REGISTRY_NAME, what="a registry name")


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
KINDS = NameSetCodec(REGISTRY, what="connection kinds")  # ADR 0015 §3
ELEMENT_KINDS = NameSetCodec(REGISTRY, what="element kinds")  # ADR 0017 §4
KIND_LIST = SetOf(REGISTRY)
DIRECTION = Choice("produces", "consumes")
AFFECTING = Text(
    pattern=rf"P-[0-9A-HJKMNP-TV-Z]{{8}}|{UNMODELLED}", what=f"a P- ID or {UNMODELLED!r}"
)
ELEMENT_OR_PORT = Text(pattern=r"[EP]-[0-9A-HJKMNP-TV-Z]{8}", what="an E- or P- ID")
REQUIREMENT_REF = Text(
    pattern=r"R-[0-9A-HJKMNP-TV-Z]{8}(#[^\s#]+)?", what="a requirement reference"
)


def _template_ref(prefix: str) -> Text:
    """`<owner>:<ID>`: a record of this type in a template context (ADR 0017 §1)."""
    return Text(
        pattern=rf"{names.SNAKE_NAME}:{prefix}-[0-9A-HJKMNP-TV-Z]{{8}}",
        what=f"a template reference `<owner>:{prefix}-…`",
    )


def _templates(prefix: str) -> FieldSpec:
    entry = InlineRecord(
        TemplateEntry,
        (FieldSpec("of", _template_ref(prefix), required=True), FieldSpec("root", _id("E"))),
        what="a template entry",
    )
    return FieldSpec("templates", SetOf(entry), default=frozenset[TemplateEntry]())


BOX = InlineRecord(
    Box,
    (
        FieldSpec("element", _id("E"), required=True),
        FieldSpec("x", Integer(minimum=0), required=True),
        FieldSpec("y", Integer(minimum=0), required=True),
        FieldSpec("width", Integer(minimum=1), required=True),
        FieldSpec("height", Integer(minimum=1), required=True),
    ),
    what="a view box",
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


def _one_box_each(record: View) -> str | None:
    seen: set[str] = set()
    for box in sorted(record.boxes, key=lambda b: (b.element, b.x, b.y)):
        if box.element in seen:
            return f"a view has one box per element; {box.element} has several"
        seen.add(box.element)
    return None


def _entries_have_roots(record: Port | Connection | Invariant) -> str | None:
    """Only elements start instances, so every other image names its instance's root."""
    if any(entry.root is None for entry in record.templates):
        return "every `templates` entry here names its `root`: only elements are instance roots"
    return None


def _abstract_or_alias(record: TypeDef) -> str | None:
    if record.refines and record.definition is not None:
        return "a type is abstract (`refines`) or an alias (`definition`), not both"
    return None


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
        FieldSpec("kinds", ELEMENT_KINDS, default=ANY_NAMES),
        FieldSpec("name", SNAKE, required=True),
        FieldSpec("parents", SetOf(_id("E")), default=frozenset[str]()),
        FieldSpec("lifecycle_status", Choice(*LIFECYCLE)),
        FieldSpec("language", REGISTRY),
        FieldSpec("language_version", VERSIONS, default=TOP),
        FieldSpec("version", VERSIONS, default=TOP),
        FieldSpec("phases", PhaseSet(), default=frozenset[Phase]()),
        FieldSpec("binds", SetOf(BINDING), default=frozenset[str]()),
        FieldSpec("satisfies", SetOf(REQUIREMENT_REF), default=frozenset[str]()),
        _templates("E"),
        FieldSpec("transient", Boolean()),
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
        FieldSpec("kinds", KINDS, default=ANY_NAMES),
        FieldSpec("type", TYPE_INTERVAL, default=TOP),
        _templates("P"),
    ),
    dotted=(
        DottedSpec(
            "affected_by", SetOf(AFFECTING, empty_is_default=False), key_check=_check_dotted_key
        ),
        ATTRS,
    ),
    validate=_entries_have_roots,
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
        FieldSpec("kinds", KINDS, default=ANY_NAMES),
        FieldSpec("type", TYPE_INTERVAL, default=TOP),
        FieldSpec("phase", PHASE),
        _templates("C"),
    ),
    dotted=(ATTRS,),
    validate=_entries_have_roots,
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
        FieldSpec("of", _id("E")),
        FieldSpec("primary", Boolean(), default=False),
        FieldSpec("depth", Integer(minimum=0), default=0),
        FieldSpec("elements", SetOf(_id("E")), default=frozenset[str]()),
        FieldSpec("expanded", SetOf(_id("E")), default=frozenset[str]()),
        FieldSpec("hidden", SetOf(_id("E")), default=frozenset[str]()),
        FieldSpec("instances", SetOf(_id("E")), default=frozenset[str]()),
        FieldSpec("boxes", SetOf(BOX), default=frozenset[Box]()),
    ),
    validate=_one_box_each,
)

KIND = RecordSpec(
    type="kind",
    stem="kinds",
    cls=Kind,
    key="name",
    id_prefix=None,
    fields=(
        FieldSpec("name", Text(pattern=names.REGISTRY_NAME, what="a kind name"), required=True),
        FieldSpec("applies_to", SetOf(Choice(*KIND_SORTS)), default=frozenset[str]()),
        FieldSpec("refines", KIND_LIST, default=frozenset[str]()),
        FieldSpec("includes", KIND_LIST, default=frozenset[str]()),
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
        FieldSpec("refines", KIND_LIST, default=frozenset[str]()),
        FieldSpec("definition", TYPES),
    ),
    validate=_abstract_or_alias,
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
        FieldSpec("grammar", Text(pattern=r"[a-z][a-z0-9_]*", what="a grammar name")),
        FieldSpec("description", DESCRIPTION),
    ),
    validate=_some_capability,
    owned=True,
)


def _shape_fields(record: Invariant) -> str | None:
    if (message := _entries_have_roots(record)) is not None:
        return message
    if record.shape == "no_path" and (not record.from_refs or not record.to_refs or record.within):
        return "a `no_path` invariant has `from` and `to`, and no `within`"
    if record.shape == "no_cycle" and (not record.within or record.from_refs or record.to_refs):
        return "a `no_cycle` invariant has `within`, and no `from` or `to`"
    return None


REFERENCES = SetOf(ELEMENT_OR_PORT)
INVARIANT = RecordSpec(
    type="invariant",
    stem="invariants",
    cls=Invariant,
    key="id",
    id_prefix="I",
    fields=(
        FieldSpec("id", _id("I"), required=True),
        FieldSpec("kind", REGISTRY, required=True),
        FieldSpec("shape", Choice(*SHAPES), required=True),
        FieldSpec("from", REFERENCES, default=frozenset[str](), attr="from_refs"),
        FieldSpec("to", REFERENCES, default=frozenset[str](), attr="to_refs"),
        FieldSpec("within", REFERENCES, default=frozenset[str]()),
        FieldSpec("unless_through", REFERENCES, default=frozenset[str]()),
        FieldSpec("satisfies", SetOf(REQUIREMENT_REF), default=frozenset[str]()),
        _templates("I"),
    ),
    validate=_shape_fields,
)


def _no_binds(record: Element) -> str | None:
    if record.binds:
        return "template elements don't bind to code (ADR 0017 §1)"
    return None


# What a project's `model/` holds, what a template context holds (a project's `templates/`
# or a pack's, ADR 0017 §1), and what a pack holds at its root (ADR 0014 §1).
MODEL_SPECS: tuple[RecordSpec, ...] = (ELEMENT, PORT, CONNECTION, VIEW, INVARIANT, KIND, TYPE)
TEMPLATE_SPECS: tuple[RecordSpec, ...] = (
    replace(ELEMENT, validate=_no_binds),
    PORT,
    CONNECTION,
    INVARIANT,
)
PACK_SPECS: tuple[RecordSpec, ...] = (KIND, TYPE, DOMAIN)
# Record files that earlier revisions had, and what replaced them.
RETIRED_STEMS = {"protocols": "protocols were replaced by templates (ADR 0017)"}
RECORD_SPECS: tuple[RecordSpec, ...] = (*MODEL_SPECS, DOMAIN)
SPECS_BY_TYPE = {spec.type: spec for spec in RECORD_SPECS}
SPECS_BY_STEM = {spec.stem: spec for spec in RECORD_SPECS}
