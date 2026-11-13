"""The LikeC4 exporter (ADR 0027 §1): a LikeC4 workspace derived from the model.

- **Elements** are elements, nested by `parent` and titled with their name. An element's
  LikeC4 kind is the first of its kinds' `must`, else `may`'s single member, else `unit`,
  with dots as `_`. `description` and `attrs.technology` are LikeC4's own properties.
- **Tags:** `lifecycle_status`, the worst severity among the findings on a record, and
  attributes that are `true` (`external`), with a style rule for some.
- **`metadata`:** the ID, other attributes, kinds, bindings, `satisfies`, templates, and
  ports with no connection. Each requirement in `satisfies` is also a `link` to its file.
- **Connections** are relations from the producing port's element to the consuming port's,
  with their kinds as one relationship kind, their type as the title (cut at 60
  characters) and their ports in `metadata`. LikeC4 refuses a relation within one
  element or between an element and its ancestor, so such a connection is listed in the
  outer element's `metadata`.
- **Views** include exactly what they draw, with their `of`; the view named `root` is
  LikeC4's `index`.

Names LikeC4 reserves get a trailing `_`, which no snake_case name has.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pernocta.model.model import Model
from pernocta.model.records import Connection, Element, Interval, NameSet, View
from pernocta.problems import Finding
from pernocta.requirements import Requirement
from pernocta.views import drawn
from pernocta.vocabulary import UNIT

VERSION = "1.60.0"  # the LikeC4 release the output is written for, and validated with
FILE = "pernocta.c4"
CONFIG = "likec4.config.json"
ROOT_VIEW = "root"
TITLE_LIMIT = 60  # a relation's title; a longer type is cut, and given whole in `metadata`

# Words LikeC4 1.60.0 refuses as a name: its keywords that can't be an identifier, and the
# reserved words of its validator. Only lowercase ones, since pernocta's names are.
RESERVED = frozenset(
    (
        "and",
        "border",
        "color",
        "description",
        "dynamic",
        "exclude",
        "extend",
        "extends",
        "from",
        "global",
        "head",
        "icon",
        "icons",
        "import",
        "include",
        "is",
        "it",
        "kind",
        "likec4lib",
        "line",
        "link",
        "metadata",
        "multiple",
        "not",
        "notation",
        "notes",
        "of",
        "opacity",
        "or",
        "order",
        "padding",
        "predicate",
        "rank",
        "rgb",
        "rgba",
        "self",
        "shape",
        "size",
        "sizing",
        "specification",
        "style",
        "summary",
        "super",
        "tag",
        "tail",
        "technology",
        "this",
        "title",
        "variant",
        "view",
        "views",
        "where",
        "with",
    )
)

# Style rules for tags, in the order they apply: a later one wins.
_BEFORE = ("proposed", "planning", "requirements_analysis", "design")
STYLES: tuple[tuple[str, str], ...] = (
    *((status, "border dashed") for status in _BEFORE),
    ("deprecated", "opacity 40%"),
    ("decommissioned", "opacity 40%"),
    ("external", "color muted"),
    ("warning", "color amber"),
    ("error", "color red"),
)
_SEVERITIES = ("info", "warning", "error")


@dataclass(frozen=True)
class Source:
    """What an export reads: the model, its requirements and findings, and where it goes."""

    name: str  # the project's
    model: Model
    requirements: Mapping[str, Requirement]
    findings: tuple[Finding, ...]
    pernocta_dir: Path
    out: Path  # where the files go: requirement links are relative to it
    views: tuple[View, ...]  # the views to export


def export(source: Source) -> dict[str, str]:
    """The workspace's files, by path relative to `source.out`."""
    return {CONFIG: _config(source.name), FILE: _Writer(source).run()}


def ident(name: str) -> str:
    """A name as a LikeC4 identifier."""
    return f"{name}_" if name in RESERVED else name


def kind_ident(name: str) -> str:
    """A registry name as a LikeC4 kind: `c4.component` is `c4_component`."""
    return ident(name.replace(".", "_"))


def _config(name: str) -> str:
    project = "".join(c if c.isalnum() or c in "-_" else "-" for c in name) or "pernocta"
    if project == "default":
        project = "default-project"
    config = {"$schema": "https://likec4.dev/schemas/config.json", "name": project}
    return json.dumps(config, indent=2) + "\n"


def _string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _strings(values: Iterable[str]) -> str:
    return "[" + ", ".join(_string(v) for v in values) + "]"


def _chosen(kinds: NameSet) -> list[str]:
    """The kinds a thing is drawn as: those it must have, else the one it may have."""
    if kinds.must:
        return sorted(kinds.must)
    if kinds.may is not None and len(kinds.may) == 1:
        return sorted(kinds.may)
    return []


def _shown(interval: Interval) -> str | None:
    if interval.is_top:
        return None
    if interval.exact is not None:
        return interval.exact
    parts = [
        f"at least {interval.must}" if interval.must else "",
        f"at most {interval.may}" if interval.may else "",
    ]
    return ", ".join(p for p in parts if p) or None


@dataclass
class _Block:
    lines: list[str] = field(default_factory=list[str])

    def add(self, depth: int, text: str) -> None:
        self.lines.append("  " * depth + text)


class _Writer:
    def __init__(self, source: Source) -> None:
        self.source = source
        self.model = source.model
        self.element_kinds: set[str] = set()
        self.relation_kinds: set[str] = set()
        self.tags: set[str] = set()
        self.severity = self._severities()
        # Connections LikeC4 can't draw, by the element they lie within.
        self.inner: dict[str, list[Connection]] = {}
        self.relations: list[Connection] = []
        for connection in sorted(self.model.connections.values(), key=lambda c: c.id):
            ends = self._ends(connection)
            if ends is None:
                continue
            source_element, target_element = ends
            if source_element == target_element or source_element in self.model.ancestors(
                target_element
            ):
                self.inner.setdefault(source_element, []).append(connection)
            elif target_element in self.model.ancestors(source_element):
                self.inner.setdefault(target_element, []).append(connection)
            else:
                self.relations.append(connection)
        self.connected = {
            port for c in self.model.connections.values() for port in (c.from_port, c.to_port)
        }

    def run(self) -> str:
        model = _Block()
        model.add(0, "model {")
        for key in self._children(None):
            self._element(model, 1, key)
        for connection in self.relations:
            self._relation(model, 1, connection)
        model.add(0, "}")
        views = self._views()
        head = [
            f"// Generated by pernocta from {self.source.name}'s model, for LikeC4 {VERSION}.",
            "// Don't edit: run `pernocta export likec4` again instead.",
            "",
        ]
        return "\n".join([*head, *self._specification(), "", *model.lines, *views]) + "\n"

    # ---- specification

    def _specification(self) -> list[str]:
        block = _Block()
        block.add(0, "specification {")
        for name in sorted(self.element_kinds):
            block.add(1, f"element {kind_ident(name)} {{")
            block.add(2, f"notation {_string(name)}")
            block.add(1, "}")
        for name in sorted(self.relation_kinds):
            block.add(1, f"relationship {name}")
        for tag in sorted(self.tags):
            block.add(1, f"tag {tag}")
        block.add(0, "}")
        return block.lines

    # ---- elements

    def _children(self, key: str | None) -> list[str]:
        return sorted(self.model.children(key), key=lambda c: self.model.elements[c].name)

    def _fqn(self, key: str) -> str:
        path = [key, *self.model.ancestors(key)]
        return ".".join(ident(self.model.elements[k].name) for k in reversed(path))

    def _element(self, block: _Block, depth: int, key: str) -> None:
        element = self.model.elements[key]
        kinds = _chosen(element.kinds)
        kind = kinds[0] if kinds else UNIT
        self.element_kinds.add(kind)
        head = f"{ident(element.name)} = {kind_ident(kind)} {_string(element.name)}"
        body = self._element_body(element, kinds)
        children = self._children(key)
        if not body and not children:
            block.add(depth, head)
            return
        block.add(depth, head + " {")
        for line in body:
            block.add(depth + 1, line)
        for child in children:
            self._element(block, depth + 1, child)
        block.add(depth, "}")

    def _element_body(self, element: Element, kinds: list[str]) -> list[str]:
        lines: list[str] = []
        tags = self._tags(element.id, element.lifecycle_status, element.attrs)
        if tags:
            lines.append(" ".join(f"#{t}" for t in tags))
        if element.description:
            lines.append(f"description {_string(element.description)}")
        technology = element.attrs.get("technology")
        if isinstance(technology, str):
            lines.append(f"technology {_string(technology)}")
        for reference in sorted(element.satisfies):
            if (link := self._link(reference)) is not None:
                lines.append(link)
        metadata: dict[str, str] = {"id": _string(element.id)}
        if len(kinds) > 1 or (kinds and element.kinds.exact is None):
            metadata["kinds"] = _strings(kinds)
        if element.language:
            metadata["language"] = _string(element.language)
        if element.binds:
            metadata["binds"] = _strings(sorted(element.binds))
        if element.satisfies:
            metadata["requirements"] = _strings(sorted(element.satisfies))
        templates = sorted(
            {
                self.model.instances[t.instance].template
                for t in element.templates
                if t.instance in self.model.instances
            }
        )
        if templates:
            metadata["templates"] = _strings(templates)
        ports = [
            self._port_text(p)
            for p in sorted(self.model.ports_of(element.id))
            if p not in self.connected
        ]
        if ports:
            metadata["ports"] = _strings(ports)
        inner = self.inner.get(element.id, [])
        if inner:
            metadata["inner_connections"] = _strings(self._connection_text(c) for c in inner)
        for key, value in sorted(self._attr_metadata(element.attrs).items()):
            metadata.setdefault(key if key not in metadata else f"attr_{key}", value)
        lines.append("metadata {")
        lines.extend(f"  {k} {v}" for k, v in metadata.items())
        lines.append("}")
        return lines

    def _tags(self, key: str, status: str | None, attrs: Mapping[str, object]) -> list[str]:
        tags: set[str] = set()
        if status is not None:
            tags.add(status)
        tags.update(name for name, value in attrs.items() if value is True)
        if (severity := self.severity.get(key)) is not None:
            tags.add(severity)
        found = sorted(ident(t) for t in tags)
        self.tags.update(found)
        return found

    def _attr_metadata(self, attrs: Mapping[str, object]) -> dict[str, str]:
        found: dict[str, str] = {}
        for name, value in attrs.items():
            if value is True or (name == "technology" and isinstance(value, str)):
                continue
            if isinstance(value, Interval):
                shown = _shown(value)
                if shown is None:
                    continue
                found[ident(name)] = _string(shown)
            else:
                found[ident(name)] = _string(
                    str(value).lower() if isinstance(value, bool) else str(value)
                )
        return found

    def _link(self, reference: str) -> str | None:
        requirement_id, _, slug = reference.partition("#")
        requirement = self.source.requirements.get(requirement_id)
        if requirement is None:
            return None
        target = os.path.relpath(self.source.pernocta_dir / requirement.file, self.source.out)
        anchor = f"#{slug}" if slug else ""
        title = f"{reference}: {requirement.title}"
        return f"link {Path(target).as_posix()}{anchor} {_string(title)}"

    def _port_text(self, key: str) -> str:
        port = self.model.ports[key]
        parts = [port.name, port.direction, ", ".join(_chosen(port.kinds))]
        if (shown := _shown(port.type)) is not None:
            parts.append(f"type {shown}")
        return " ".join(p for p in parts if p)

    # ---- relations

    def _ends(self, connection: Connection) -> tuple[str, str] | None:
        ports = self.model.ports
        if connection.from_port not in ports or connection.to_port not in ports:
            return None
        source, target = ports[connection.from_port].element, ports[connection.to_port].element
        if source not in self.model.elements or target not in self.model.elements:
            return None
        return source, target

    def _connection_text(self, connection: Connection) -> str:
        source = self.model.port_path(connection.from_port)
        target = self.model.port_path(connection.to_port)
        return f"{connection.id}: {source} → {target}"

    def _relation(self, block: _Block, depth: int, connection: Connection) -> None:
        ends = self._ends(connection)
        assert ends is not None
        kinds = _chosen(connection.kinds)
        arrow = "->"
        if kinds:
            kind = "_".join(kind_ident(k) for k in kinds)
            self.relation_kinds.add(kind)
            arrow = f"-[{kind}]->"
        head = f"{self._fqn(ends[0])} {arrow} {self._fqn(ends[1])}"
        payload = _shown(connection.type)
        if payload is not None:
            short = len(payload) <= TITLE_LIMIT
            head += f" {_string(payload if short else payload[: TITLE_LIMIT - 1] + '…')}"
        block.add(depth, head + " {")
        tags = self._tags(connection.id, None, connection.attrs)
        if tags:
            block.add(depth + 1, " ".join(f"#{t}" for t in tags))
        if connection.description:
            block.add(depth + 1, f"description {_string(connection.description)}")
        block.add(depth + 1, "metadata {")
        metadata = {
            "id": _string(connection.id),
            "source_port": _string(self.model.port_path(connection.from_port) or ""),
            "target_port": _string(self.model.port_path(connection.to_port) or ""),
        }
        if len(kinds) > 1 or (kinds and connection.kinds.exact is None):
            metadata["kinds"] = _strings(kinds)
        if payload is not None and len(payload) > TITLE_LIMIT:
            metadata["type"] = _string(payload)
        for key, value in sorted(self._attr_metadata(connection.attrs).items()):
            metadata.setdefault(key if key not in metadata else f"attr_{key}", value)
        for key, value in metadata.items():
            block.add(depth + 2, f"{key} {value}")
        block.add(depth + 1, "}")
        block.add(depth, "}")

    # ---- views

    def _views(self) -> list[str]:
        if not self.source.views:
            return []
        block = _Block()
        block.add(0, "")
        block.add(0, "views {")
        for tag, style in STYLES:
            if tag in self.tags:
                block.add(1, f"style element.tag = #{tag} {{")
                block.add(2, style)
                block.add(1, "}")
        for view in sorted(self.source.views, key=lambda v: v.name):
            self._view(block, view)
        block.add(0, "}")
        return block.lines

    def _view(self, block: _Block, view: View) -> None:
        name = "index" if view.name == ROOT_VIEW else ident(view.name)
        of = view.of if view.of in self.model.elements else None
        head = f"view {name}" + (f" of {self._fqn(of)}" if of is not None else "")
        block.add(1, head + " {")
        block.add(2, f"title {_string(view.name)}")
        if view.description:
            block.add(2, f"description {_string(view.description)}")
        included = set(drawn(self.model, view))
        if of is not None:
            included.add(of)
        shown = sorted(self._fqn(e) for e in included)
        if shown:
            block.add(2, "include")
            for i, fqn in enumerate(shown):
                block.add(3, fqn + ("," if i < len(shown) - 1 else ""))
        block.add(1, "}")

    # ---- findings

    def _severities(self) -> dict[str, str]:
        """The worst severity among each element's and connection's findings; a port's
        count toward its element's."""
        worst: dict[str, str] = {}
        for finding in self.source.findings:
            record = finding.location.record
            if record is None:
                continue
            if record in self.model.ports:
                record = self.model.ports[record].element
            if record not in self.model.elements and record not in self.model.connections:
                continue
            severity = str(finding.severity)
            if _SEVERITIES.index(severity) > _SEVERITIES.index(worst.get(record, "info")):
                worst[record] = severity
            else:
                worst.setdefault(record, severity)
        return worst
