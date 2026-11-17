"""The LikeC4 exporter (ADR 0027 §1): a LikeC4 workspace derived from the model.

- **Elements** are elements, nested by `parent` and titled with their name. An element's
  LikeC4 kind is the first of its kinds' `must`, else `may`'s single member, else `unit`,
  with dots as `_`; its icon is that kind's (the kind's own, or the one its ancestors agree
  on), copied into `icons/`. `description` and `attrs.technology` are LikeC4's own
  properties.
- **Tags:** `lifecycle_status`, the worst severity among the findings on a record, and
  attributes that are `true` (`external`). Severity is the colour: yellow, orange or red;
  `external` is muted. Colour is the one channel findings use, so that a structural diff
  (ADR 0029) can take the border and opacity.
- **`metadata`:** the ID, other attributes, kinds, bindings, `satisfies`, templates, the
  findings, and ports with no connection. Each requirement in `satisfies` is also a `link`
  to its file.
- **Connections** are relations from the producing port's element to the consuming port's,
  with their kinds as one relationship kind, their type as the title (cut at 60
  characters; none for `nothing`) and their ports in `metadata`. The arrowhead says the
  kinds: filled for `trigger`, hollow for `data` alone, open for `requires` alone. Two
  opposite connections of one type are one relation with a head at each end, each end's
  from its own connection's kinds. LikeC4 refuses a relation within one element or between
  an element and its ancestor, so such a connection is listed in the outer element's
  `metadata`.
- **Views** include exactly what they draw, with their `of`; the view named `root` is
  LikeC4's `index`. Each view's description goes on with the project's stats and every
  finding: those on elements and connections, then the others.

The project's own names are shown without `custom.` (`custom.model_files` reads
`model_files`), and in full in `metadata`. Names LikeC4 reserves get a trailing `_`, which
no snake_case name has.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable, Mapping, Set
from dataclasses import dataclass, field
from pathlib import Path

from pernocta.check.stats import Stats
from pernocta.model.model import Model
from pernocta.model.records import Connection, Element, Interval, NameSet, View
from pernocta.problems import Finding
from pernocta.requirements import Requirement
from pernocta.views import drawn
from pernocta.vocabulary import DATA, NOTHING_TYPE, PROJECT, REQUIRES, TRIGGER, UNIT

VERSION = "1.60.0"  # the LikeC4 release the output is written for, and validated with
FILE = "pernocta.c4"
CONFIG = "likec4.config.json"
ICONS = "icons"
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

# Colours LikeC4 lacks, defined in the specification when used.
COLORS = {"yellow": "#EAB308", "orange": "#F97316"}
SEVERITY_COLORS = {"info": "yellow", "warning": "orange", "error": "red"}
# Style rules for tags, in the order they apply: a later one wins.
STYLES: tuple[tuple[str, str], ...] = (
    ("external", "muted"),
    *SEVERITY_COLORS.items(),
)
_SEVERITIES = tuple(SEVERITY_COLORS)
_PROJECT_NAME = re.compile(rf"(?<![\w.]){PROJECT}\.(?=[a-z])")


def _no_icon(kind: str) -> None:
    del kind


def _itself(kind: str) -> Set[str]:
    return {kind}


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
    stats: Stats | None = None
    # A kind's icon, as SVG text: its own or the one its ancestors agree on, if usable.
    icon: Callable[[str], str | None] = _no_icon
    # Every kind a kind is, itself included: how `python.call` is known to be a trigger.
    ancestors: Callable[[str], Set[str]] = _itself


def export(source: Source) -> dict[str, str]:
    """The workspace's files, by path relative to `source.out`."""
    writer = _Writer(source)
    text = writer.run()
    return {CONFIG: _config(source.name), FILE: text, **writer.icon_files}


def ident(name: str) -> str:
    """A name as a LikeC4 identifier."""
    return f"{name}_" if name in RESERVED else name


def kind_ident(name: str) -> str:
    """A registry name as a LikeC4 kind: `c4.component` is `c4_component`."""
    return ident(name.replace(".", "_"))


def short(text: str) -> str:
    """Names in `text` without the project's owner: `custom.model_files` reads `model_files`."""
    return _PROJECT_NAME.sub("", text)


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


def _markdown(text: str) -> str:
    """Text for a `'''` string, which LikeC4 reads as Markdown."""
    return text.replace("\\", "\\\\").replace("'", "\\'")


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


def _unique[K](names: Mapping[K, tuple[str, str]]) -> dict[K, str]:
    """Each key's short identifier, or its full one where short ones would collide."""
    count: dict[str, int] = {}
    for brief, _ in names.values():
        count[brief] = count.get(brief, 0) + 1
    return {key: brief if count[brief] == 1 else full for key, (brief, full) in names.items()}


@dataclass
class _Block:
    lines: list[str] = field(default_factory=list[str])

    def add(self, depth: int, text: str) -> None:
        self.lines.append("  " * depth + text if text else "")


@dataclass(frozen=True)
class _Relation:
    """One relation: a connection, or two opposite ones of one type (`<->`)."""

    connections: tuple[Connection, ...]
    source: str  # element keys
    target: str
    kinds: tuple[str, ...]  # its LikeC4 kind: the kinds its connections share
    payload: str | None

    @property
    def both_ways(self) -> bool:
        return len(self.connections) == 2


class _Writer:
    def __init__(self, source: Source) -> None:
        self.source = source
        self.model = source.model
        self.tags: set[str] = set()
        self.colors: set[str] = set()
        self.icon_files: dict[str, str] = {}
        self.severity = self._severities()
        # Connections LikeC4 can't draw, by the element they lie within.
        self.inner: dict[str, list[Connection]] = {}
        drawable: list[tuple[Connection, str, str]] = []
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
                drawable.append((connection, source_element, target_element))
        self.relations = self._pair(drawable)
        self.connected = {
            port for c in self.model.connections.values() for port in (c.from_port, c.to_port)
        }
        self.found = self._findings()
        self.kind_of = {key: self._kind(e) for key, e in self.model.elements.items()}
        self.element_kinds = _unique(
            {k: (kind_ident(short(k)), kind_ident(k)) for k in set(self.kind_of.values())}
        )
        self.relation_kinds = _unique(
            {
                r.kinds: (
                    "_".join(kind_ident(short(k)) for k in r.kinds),
                    "_".join(kind_ident(k) for k in r.kinds),
                )
                for r in self.relations
                if r.kinds
            }
        )

    def run(self) -> str:
        model = _Block()
        model.add(0, "model {")
        for key in self._children(None):
            self._element(model, 1, key)
        for relation in self.relations:
            self._relation(model, 1, relation)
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
        for name, kind in sorted(self.element_kinds.items(), key=lambda item: item[1]):
            block.add(1, f"element {kind} {{")
            block.add(2, f"notation {_string(short(name))}")
            block.add(1, "}")
        for kinds, kind in sorted(self.relation_kinds.items(), key=lambda item: item[1]):
            block.add(1, f"relationship {kind} {{")
            block.add(2, f"notation {_string(', '.join(short(k) for k in kinds))}")
            block.add(2, f"head {self._head(kinds)}")
            block.add(1, "}")
        for tag in sorted(self.tags):
            block.add(1, f"tag {tag}")
        for color in sorted(self.colors & set(COLORS)):
            block.add(1, f"color {color} {COLORS[color]}")
        block.add(0, "}")
        return block.lines

    # ---- elements

    def _children(self, key: str | None) -> list[str]:
        return sorted(self.model.children(key), key=lambda c: self.model.elements[c].name)

    def _fqn(self, key: str) -> str:
        path = [key, *self.model.ancestors(key)]
        return ".".join(ident(self.model.elements[k].name) for k in reversed(path))

    def _kind(self, element: Element) -> str:
        kinds = _chosen(element.kinds)
        return kinds[0] if kinds else UNIT

    def _element(self, block: _Block, depth: int, key: str) -> None:
        element = self.model.elements[key]
        kind = self.element_kinds[self.kind_of[key]]
        head = f"{ident(element.name)} = {kind} {_string(element.name)}"
        body = self._element_body(element, _chosen(element.kinds))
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
        if (icon := self._icon(self.kind_of[element.id])) is not None:
            lines.append(f"icon {icon}")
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
        if found := self.found.get(element.id):
            metadata["findings"] = _strings(found)
        for key, value in sorted(self._attr_metadata(element.attrs).items()):
            metadata.setdefault(key if key not in metadata else f"attr_{key}", value)
        lines.append("metadata {")
        lines.extend(f"  {k} {v}" for k, v in metadata.items())
        lines.append("}")
        return lines

    def _icon(self, kind: str) -> str | None:
        """The icon's path, relative to the workspace; its file is written with it."""
        name = f"{ICONS}/{kind_ident(kind)}.svg"
        if name not in self.icon_files:
            svg = self.source.icon(kind)
            if svg is None:
                return None
            self.icon_files[name] = svg
        return f"./{name}"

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

    def _pair(self, drawable: list[tuple[Connection, str, str]]) -> list[_Relation]:
        """Relations, in connection order: two opposite connections of one known type are
        one, at the first's place."""
        waiting: dict[tuple[str, str, str], list[Connection]] = {}
        for connection, source, target in drawable:
            if (payload := _shown(connection.type)) is not None:
                waiting.setdefault((source, target, payload), []).append(connection)
        paired: set[str] = set()
        relations: list[_Relation] = []
        for connection, source, target in drawable:
            if connection.id in paired:
                continue
            payload = _shown(connection.type)
            kinds = _chosen(connection.kinds)
            opposite = [
                c for c in waiting.get((target, source, payload or ""), []) if c.id not in paired
            ]
            if payload is not None and opposite:
                other = opposite[0]
                paired |= {connection.id, other.id}
                shared = tuple(k for k in kinds if k in _chosen(other.kinds))
                relations.append(_Relation((connection, other), source, target, shared, payload))
            else:
                relations.append(_Relation((connection,), source, target, tuple(kinds), payload))
        return relations

    def _head(self, kinds: Iterable[str]) -> str:
        """The arrowhead for a connection's kinds: filled for a trigger, hollow for data
        alone, open for a dependency alone."""
        known: set[str] = set()
        for kind in kinds:
            known |= {kind, *self.source.ancestors(kind)}
        if TRIGGER in known:
            return "normal"
        if DATA in known:
            return "onormal"
        if REQUIRES in known:
            return "open"
        return "normal"

    def _connection_text(self, connection: Connection, details: bool = False) -> str:
        """`C-…: a:out → b:in`, with its kinds and phase if `details`."""
        source = self.model.port_path(connection.from_port)
        target = self.model.port_path(connection.to_port)
        text = f"{connection.id}: {source} → {target}"
        extra = [*_chosen(connection.kinds), *([connection.phase] if connection.phase else [])]
        return text + (f" ({', '.join(extra)})" if details and extra else "")

    def _relation(self, block: _Block, depth: int, relation: _Relation) -> None:
        first = relation.connections[0]
        arrow = "<->" if relation.both_ways else "->"
        if relation.kinds:
            arrow = f"-[{self.relation_kinds[relation.kinds]}]{arrow}"
        head = f"{self._fqn(relation.source)} {arrow} {self._fqn(relation.target)}"
        payload = relation.payload
        title = None if payload in (None, NOTHING_TYPE) else short(payload)
        if title is not None and len(title) > TITLE_LIMIT:
            title = title[: TITLE_LIMIT - 1] + "…"
        if title is not None:
            head += f" {_string(title)}"
        block.add(depth, head + " {")
        tags: set[str] = set()
        for connection in relation.connections:
            tags.update(self._tags(connection.id, None, connection.attrs))
        if tags:
            block.add(depth + 1, " ".join(f"#{t}" for t in sorted(tags)))
        if relation.both_ways:
            text = "\n\n".join(
                f"{mark} {c.description}"
                for mark, c in zip(("→", "←"), relation.connections, strict=True)
                if c.description
            )
        else:
            text = first.description or ""
        if text:
            block.add(depth + 1, f"description {_string(text)}")
        style: list[str] = []
        if relation.both_ways:
            style += [
                f"head {self._head(_chosen(first.kinds))}",
                f"tail {self._head(_chosen(relation.connections[1].kinds))}",
            ]
        if (color := self._color(c.id for c in relation.connections)) is not None:
            style.append(f"color {color}")
        if style:
            block.add(depth + 1, "style {")
            for line in style:
                block.add(depth + 2, line)
            block.add(depth + 1, "}")
        block.add(depth + 1, "metadata {")
        if relation.both_ways:
            metadata = {
                "connections": _strings(
                    self._connection_text(c, details=True) for c in relation.connections
                )
            }
        else:
            kinds = _chosen(first.kinds)
            metadata = {
                "id": _string(first.id),
                "source_port": _string(self.model.port_path(first.from_port) or ""),
                "target_port": _string(self.model.port_path(first.to_port) or ""),
            }
            if len(kinds) > 1 or (kinds and first.kinds.exact is None):
                metadata["kinds"] = _strings(kinds)
            if first.phase:
                metadata["phase"] = _string(first.phase)
        if payload is not None and payload != title:
            metadata["type"] = _string(payload)
        found = [f for c in relation.connections for f in self.found.get(c.id, [])]
        if found:
            metadata["findings"] = _strings(found)
        for connection in relation.connections:
            for key, value in sorted(self._attr_metadata(connection.attrs).items()):
                metadata.setdefault(key if key not in metadata else f"attr_{key}", value)
        for key, value in metadata.items():
            block.add(depth + 2, f"{key} {value}")
        block.add(depth + 1, "}")
        block.add(depth, "}")

    def _color(self, keys: Iterable[str]) -> str | None:
        """The colour of the worst severity among the records' findings."""
        found = [self.severity[k] for k in keys if k in self.severity]
        if not found:
            return None
        color = SEVERITY_COLORS[max(found, key=_SEVERITIES.index)]
        self.colors.add(color)
        return color

    # ---- views

    def _views(self) -> list[str]:
        if not self.source.views:
            return []
        block = _Block()
        block.add(0, "")
        block.add(0, "views {")
        for tag, color in STYLES:
            if tag in self.tags:
                self.colors.add(color)
                block.add(1, f"style element.tag = #{tag} {{")
                block.add(2, f"color {color}")
                block.add(1, "}")
        notes = self._notes()
        for view in sorted(self.source.views, key=lambda v: v.name):
            self._view(block, view, notes)
        block.add(0, "}")
        return block.lines

    def _view(self, block: _Block, view: View, notes: list[str]) -> None:
        name = "index" if view.name == ROOT_VIEW else ident(view.name)
        of = view.of if view.of in self.model.elements else None
        head = f"view {name}" + (f" of {self._fqn(of)}" if of is not None else "")
        block.add(1, head + " {")
        block.add(2, f"title {_string(view.name)}")
        text = [view.description, ""] if view.description else []
        block.add(2, "description '''")
        for line in _markdown("\n".join([*text, *notes])).split("\n"):
            block.add(3, line)
        block.add(2, "'''")
        included = set(drawn(self.model, view))
        if of is not None:
            included.add(of)
        shown = sorted(self._fqn(e) for e in included)
        if shown:
            block.add(2, "include")
            for i, fqn in enumerate(shown):
                block.add(3, fqn + ("," if i < len(shown) - 1 else ""))
        block.add(1, "}")

    def _notes(self) -> list[str]:
        """What every view's description goes on with, in Markdown: the stats, then the
        findings on elements and connections, then the others."""
        lines: list[str] = []
        if (stats := self.source.stats) is not None:
            records = ", ".join(f"{n} {_noun(n, t)}" for t, n in stats.records.items())
            rate = stats.per_thousand
            per = "no code is bound" if rate is None else f"{rate} records per thousand lines"
            lines += [
                "### Stats",
                "",
                f"- {stats.total} {_noun(stats.total, 'record')}"
                + (f": {records}" if records else ""),
                f"- {stats.elements} {_noun(stats.elements, 'element')}: {stats.bound} bound, "
                f"{stats.planned} planned, {stats.external} external",
                f"- {stats.unmapped} unmapped {_noun(stats.unmapped, 'file')}",
                f"- {stats.bound_lines:,} bound {_noun(stats.bound_lines, 'line')}; {per}",
                "",
            ]
        attached: list[tuple[str, str]] = []
        others: list[str] = []
        for finding in self.source.findings:
            text = _finding_text(finding)
            if (label := self._label(finding.location.record)) is not None:
                attached.append((label, text))
                continue
            location = finding.location
            where = location.record
            if where is None and location.file is not None:
                where = _relative(location.file, self.source)
            if where is not None and location.field is not None:
                where += f".{location.field}"
            others.append(f"- {text}" + (f" (`{where}`)" if where else ""))
        lines += ["### Findings", ""]
        if attached:
            lines += [f"- `{label}`: {text}" for label, text in sorted(attached)]
        else:
            lines.append("None on elements or connections." if others else "None.")
        if others:
            lines += ["", "### Other findings", "", *others]
        return lines

    def _label(self, record: str | None) -> str | None:
        """How a finding's record is named in a view's description, if it is an element, a
        port or a connection."""
        if record is None:
            return None
        if record in self.model.elements:
            return self.model.path(record) or record
        if record in self.model.ports:
            return self.model.port_path(record) or record
        if record in self.model.connections:
            return self._connection_text(self.model.connections[record])
        return None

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

    def _findings(self) -> dict[str, list[str]]:
        """The findings on each element and connection, as text for `metadata`. A port's are
        its element's, and those of a connection LikeC4 can't draw its outer element's."""
        outer = {c.id: key for key, inner in self.inner.items() for c in inner}
        found: dict[str, list[str]] = {}
        for finding in self.source.findings:
            record = finding.location.record
            if record is None:
                continue
            text = _finding_text(finding)
            if record in self.model.ports:
                port = self.model.ports[record]
                record, text = port.element, f"port {port.name}: {text}"
            elif record in outer:
                record, text = outer[record], f"{record}: {text}"
            if record in self.model.elements or record in self.model.connections:
                found.setdefault(record, []).append(text)
        return found


def _finding_text(finding: Finding) -> str:
    return f"{finding.code} {finding.severity}: {' '.join(finding.message.split())}"


def _relative(file: Path, source: Source) -> str:
    try:
        return file.resolve().relative_to(source.pernocta_dir.parent).as_posix()
    except ValueError:
        return file.as_posix()


def _noun(n: int, noun: str) -> str:
    noun = "template record" if noun == "template" else noun
    return f"{noun}{'s' * (n != 1)}"
