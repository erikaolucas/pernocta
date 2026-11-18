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

Imports (the `edges` capability, ADR 0030 §2) are found the same way: `import` and `from …
import` statements, from the module, class, function or method they are written in. An
import as the module loads is `load`, one inside a function `run`, and one under `if
TYPE_CHECKING:` `build`. `from a.b import c` may name `a.b:c`, the module `a.b.c`, or, for
a name `a.b` only imports, the module `a.b` itself; relative imports are read from the
file's package. `__future__` imports aren't imports of anything.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, cast

from pernocta.packapi import (
    Answer,
    BindingScheme,
    Definition,
    DefinitionIndex,
    EdgeScheme,
    Grammar,
    Import,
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
    python = pack.grammar("python")
    pack.binding("python", PythonBindings(python))
    pack.edges("python", PythonImports(python))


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


# ---- imports


class PythonImports(EdgeScheme):
    id = "python"

    def __init__(self, grammar: Grammar) -> None:
        self.grammar = grammar

    def imports(self, file: SourceFile) -> list[Import]:
        module = _module(file.path, _roots(file.settings))
        if module is None:
            raise LookupError(f"{file.path} isn't a module below any of the source roots")
        package = module if file.path.endswith(("__init__.py", "__init__.pyi")) else ""
        package = package or module.rpartition(".")[0]
        found: list[Import] = []
        _Imports(module, package, found).walk(self.grammar.parse(file.source).root, module, "")
        return found


class _Imports:
    def __init__(self, module: str, package: str, found: list[Import]) -> None:
        self.module = module
        self.package = package
        self.found = found

    def walk(
        self, node: SyntaxNode, source: str, prefix: str, phase: str = "load", inside: bool = False
    ) -> None:
        """`source` is the definition imports here are from; `prefix`, the qualified name
        definitions here start with; `inside`, whether this is a function's body."""
        for child in node.named_children:
            if child.type == "import_statement":
                self._import(child, source, phase)
            elif child.type == "import_from_statement":
                self._from(child, source, phase)
            elif child.type == "decorated_definition":
                self.walk(child, source, prefix, phase, inside)
            elif child.type in ("class_definition", "function_definition") and not inside:
                name = child.field("name")
                qualname = prefix + (name.text if name is not None else "")
                symbol = f"{self.module}:{qualname}" if name is not None else source
                in_function = child.type == "function_definition"
                body_phase = "run" if in_function and phase == "load" else phase
                self.walk(child, symbol, f"{qualname}.", body_phase, in_function)
            elif child.type == "if_statement" and _type_checking(child):
                consequence = child.field("consequence")
                if consequence is not None:
                    self.walk(consequence, source, prefix, "build", inside)
                for alternative in child.fields("alternative"):
                    self.walk(alternative, source, prefix, phase, inside)
            else:
                body_phase = "run" if child.type == "lambda" else phase
                self.walk(child, source, prefix, body_phase, inside)

    def _import(self, node: SyntaxNode, source: str, phase: str) -> None:
        for name in node.fields("name"):
            dotted = name.field("name") if name.type == "aliased_import" else name
            if dotted is not None:
                self._add(source, (dotted.text,), dotted.text, node, phase)

    def _from(self, node: SyntaxNode, source: str, phase: str) -> None:
        written = node.field("module_name")
        if written is None:
            return
        base = self._absolute(written)
        names = [n.field("name") if n.type == "aliased_import" else n for n in node.fields("name")]
        if base is None:
            self._add(source, (), written.text, node, phase)  # above the top-level package
            return
        if not names:  # `from a import *`
            self._add(source, (base,), written.text, node, phase)
            return
        for name in names:
            if name is None:
                continue
            within = f"{base}.{name.text}" if base else name.text
            targets = (f"{base}:{name.text}", within, base) if base else (within,)
            self._add(source, targets, written.text, node, phase)

    def _absolute(self, written: SyntaxNode) -> str | None:
        """The module a `from` names, with relative imports read from the file's package:
        `""` is the top level itself, None is above it."""
        if written.type != "relative_import":
            return written.text
        prefix = next((c for c in written.named_children if c.type == "import_prefix"), None)
        dots = len(prefix.text) if prefix is not None else 1
        rest = next((c.text for c in written.named_children if c.type == "dotted_name"), "")
        parts = self.package.split(".") if self.package else []
        if dots - 1 > len(parts):
            return None
        base = parts[: len(parts) - (dots - 1)]
        return ".".join([*base, *([rest] if rest else [])])

    def _add(
        self, source: str, targets: tuple[str, ...], specifier: str, node: SyntaxNode, phase: str
    ) -> None:
        targets = tuple(dict.fromkeys(t for t in targets if t and _symbol(t)))
        self.found.append(Import(source, targets, specifier, node.range, cast(Any, phase)))


def _type_checking(node: SyntaxNode) -> bool:
    condition = node.field("condition")
    return condition is not None and condition.text in ("TYPE_CHECKING", "typing.TYPE_CHECKING")


def _symbol(text: str) -> bool:
    module, _, qualname = text.partition(":")
    return _dotted(module) and (not qualname or _dotted(qualname))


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
