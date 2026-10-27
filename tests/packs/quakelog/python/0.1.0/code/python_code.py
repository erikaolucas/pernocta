"""Python bindings: `python:<module>` or `python:<module>:<qualname>` (ADR 0004).

The canonical form is the one `pkgutil.resolve_name` reads: a dotted module path, then
`:` and the dotted qualified name inside it (`quakelog.store:EventStore.upsert`). Modules
are named from their files' paths below the project's source roots:

    [pack.python]
    include = ["src/**/*.py"]   # the files this pack reads (the core's key)
    roots = ["src"]             # where top-level packages start; default ["src", "."]

Definitions are found with Tree-sitter, from syntax alone: modules, classes, functions,
methods, and variables assigned at module or class level, including inside `if`, `try`
and `with` blocks. Names only imported into a module (re-exports) aren't definitions;
resolving them needs semantics (SCIP), which comes later.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, cast

from pernocta.packapi import (
    Answer,
    BindingScheme,
    Definition,
    DefinitionIndex,
    Grammar,
    Partial,
    Position,
    Range,
    Registrar,
    Resolution,
    SourceFile,
    SyntaxNode,
)

DEFAULT_ROOTS = ("src", ".")
SETTINGS = frozenset({"include", "roots"})
# Statements whose blocks still define names in the enclosing module or class.
COMPOUND = frozenset(
    {
        "block",
        "if_statement",
        "elif_clause",
        "else_clause",
        "try_statement",
        "except_clause",
        "except_group_clause",
        "finally_clause",
        "with_statement",
        "for_statement",
        "while_statement",
        "match_statement",
        "case_clause",
    }
)


def register(pack: Registrar) -> None:
    pack.binding("python", PythonBindings(pack.grammar("python")))


class PythonBindings(BindingScheme):
    id = "python"

    def __init__(self, grammar: Grammar) -> None:
        self.grammar = grammar

    def settings_problems(self, settings: Mapping[str, Any]) -> list[str]:
        problems = [f"unknown key {k!r}" for k in sorted(set(settings) - SETTINGS)]
        roots: object = settings.get("roots", list(DEFAULT_ROOTS))
        if not isinstance(roots, list) or not all(_relative(r) for r in cast(list[object], roots)):
            problems.append('`roots` is a list of relative directories, such as ["src"]')
        return problems

    # ---- definitions

    def definitions(self, file: SourceFile) -> Sequence[Definition] | Partial:
        module = _module(file.path, _roots(file.settings))
        if module is None:
            return Partial((), f"{file.path} isn't a module below any of the source roots")
        tree = self.grammar.parse(file.source)
        start = Position(1, 1)
        found = [
            Definition(
                module,
                "module",
                file.path,
                Range(start, tree.position(len(file.source))),
                Range(start, start),
            )
        ]
        _Walker(module, file.path, found).walk(tree.root, "", module, in_class=False)
        if tree.root.has_error:
            return Partial(found, f"{file.path} has syntax errors")
        return found

    # ---- resolving

    def resolve(self, symbol: str, index: DefinitionIndex) -> Resolution:
        module, _, qualname = symbol.partition(":")
        if not _dotted(module) or (qualname and not _dotted(qualname)) or symbol.count(":") > 1:
            return Resolution(
                Answer.NO, reason=f"{symbol!r} isn't `<module>` or `<module>:<qualname>`"
            )
        modules = [d for d in index.by_symbol(module) if d.kind == "module"]
        if not modules:
            if index.incomplete:
                return Resolution(
                    Answer.UNKNOWN,
                    reason=f"no module {module}, but not every file could be read: "
                    + ", ".join(sorted(index.incomplete)),
                )
            return Resolution(Answer.NO, reason=f"no module {module}")
        if not qualname:
            return Resolution(Answer.YES, tuple(modules))
        found = index.by_symbol(symbol)
        if found:
            return Resolution(Answer.YES, found)
        unread = sorted(m.file for m in modules if m.file in index.incomplete)
        if unread:
            return Resolution(Answer.UNKNOWN, reason="; ".join(index.incomplete[f] for f in unread))
        return Resolution(Answer.NO, reason=f"module {module} defines no {qualname}")


class _Walker:
    def __init__(self, module: str, path: str, found: list[Definition]) -> None:
        self.module = module
        self.path = path
        self.found = found
        self.seen = {module}

    def walk(self, container: SyntaxNode, prefix: str, parent: str, in_class: bool) -> None:
        for statement in _statements(container):
            outer = statement
            if statement.type == "decorated_definition":
                inner = statement.field("definition")
                if inner is None:
                    continue
                statement = inner
            if statement.type == "class_definition":
                name = statement.field("name")
                body = statement.field("body")
                if name is None:
                    continue
                symbol = self._add(prefix + name.text, "class", outer, name, parent)
                if body is not None and symbol is not None:
                    self.walk(body, f"{prefix}{name.text}.", symbol, in_class=True)
            elif statement.type == "function_definition":
                name = statement.field("name")
                if name is not None:
                    kind = "method" if in_class else "function"
                    self._add(prefix + name.text, kind, outer, name, parent)
            elif statement.type == "expression_statement":
                for assignment in statement.named_children:
                    target = assignment.field("left") if assignment.type == "assignment" else None
                    if target is not None and target.type == "identifier":
                        self._add(prefix + target.text, "variable", outer, target, parent)

    def _add(
        self, qualname: str, kind: str, node: SyntaxNode, name: SyntaxNode, parent: str
    ) -> str | None:
        symbol = f"{self.module}:{qualname}"
        if symbol in self.seen:
            return symbol  # a redefinition: the first one stands for it
        self.seen.add(symbol)
        self.found.append(Definition(symbol, kind, self.path, node.range, name.range, parent))
        return symbol


def _statements(container: SyntaxNode) -> list[SyntaxNode]:
    found: list[SyntaxNode] = []
    for child in container.named_children:
        if child.type in COMPOUND:
            found += _statements(child)
        elif child.type in (
            "class_definition",
            "function_definition",
            "decorated_definition",
            "expression_statement",
        ):
            found.append(child)
    return found


# ---- module names


def _roots(settings: Mapping[str, Any]) -> list[str]:
    roots: object = settings.get("roots", list(DEFAULT_ROOTS))
    if not isinstance(roots, list):
        return list(DEFAULT_ROOTS)
    return [r.strip("/") for r in cast(list[object], roots) if isinstance(r, str) and _relative(r)]


def _module(path: str, roots: list[str]) -> str | None:
    """The module a file is, from the most specific root it lies below."""
    if not (path.endswith(".py") or path.endswith(".pyi")):
        return None
    for root in sorted(roots, key=lambda r: (r == ".", -len(r))):
        prefix = "" if root == "." else root + "/"
        if not path.startswith(prefix):
            continue
        parts = path[len(prefix) :].rsplit(".", 1)[0].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if parts and all(p.isidentifier() for p in parts):
            return ".".join(parts)
    return None


def _relative(root: object) -> bool:
    return isinstance(root, str) and not root.startswith("/") and ".." not in root.split("/")


def _dotted(text: str) -> bool:
    return bool(text) and all(part.isidentifier() for part in text.split("."))
