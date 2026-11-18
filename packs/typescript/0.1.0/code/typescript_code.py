"""TypeScript bindings: `typescript:<module>`, `typescript:<module>#<export>` or
`typescript:<module>#<export>.<member>` (ADR 0030 §1).

A module is a file, named by its path from the project root without its extension
(`src/core/scene` for `src/core/scene.ts`); `.d.ts` files are modules too. A module path
that names no file names the directory's `index` (`src/core` for `src/core/index.ts`), as
TypeScript resolves it. `.ts`, `.mts` and `.cts` files are read with the `typescript`
grammar; `.tsx`, `.jsx` and JavaScript files, which may hold JSX, with `tsx`.

    [pack.typescript]
    include = ["src/**/*.ts", "src/**/*.tsx"]  # the files this pack reads (the core's key)
    base_url = "."                             # tsconfig's `baseUrl`, from the project root
    paths = { "@/*" = ["src/*"] }              # tsconfig's `paths`, against `base_url`

Definitions are found with Tree-sitter, from syntax alone: the module, what it exports
(declarations, `export { … }` of its own names, `export default`), the exported members of
exported namespaces, and the methods and fields of exported classes. What a module only
re-exports from another (`export { x } from`, `export *`) isn't a definition of its own:
resolving it needs semantics (SCIP).

Imports (the `edges` capability, ADR 0030 §2): `import` and `import … = require()`, re-exports
(`export … from`), and calls of `require()` and `import()`. Type-only imports and
re-exports are `build`; anything inside a function is `run`; the rest `load`. A specifier
is resolved as TypeScript resolves it without a type checker: relative to the file, through
`paths` and `base_url`, with a `.js`-style extension read as the module it compiles from.
What resolves to no module of the project, such as a package (`react`), is outside it.
"""

from __future__ import annotations

import posixpath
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

SETTINGS = frozenset({"include", "base_url", "paths"})
# Longest first, so `.d.ts` is stripped whole.
EXTENSIONS = (
    ".d.mts",
    ".d.cts",
    ".d.ts",
    ".mts",
    ".cts",
    ".tsx",
    ".jsx",
    ".mjs",
    ".cjs",
    ".ts",
    ".js",
)
TSX = (".tsx", ".jsx", ".js", ".mjs", ".cjs")  # files that may hold JSX
DECLARATIONS = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "class_declaration": "class",
    "abstract_class_declaration": "class",
    "interface_declaration": "interface",
    "type_alias_declaration": "type",
    "enum_declaration": "enum",
    "internal_module": "namespace",
}
VARIABLES = ("lexical_declaration", "variable_declaration")
MEMBERS = {
    "method_definition": "method",
    "method_signature": "method",
    "abstract_method_signature": "method",
    "public_field_definition": "field",
}
FUNCTIONS = frozenset(
    {
        "function_declaration",
        "generator_function_declaration",
        "function_expression",
        "generator_function",
        "arrow_function",
        "method_definition",
    }
)


def register(pack: Registrar) -> None:
    grammars = {"typescript": pack.grammar("typescript"), "tsx": pack.grammar("tsx")}
    pack.binding("typescript", TypeScriptBindings(grammars))
    pack.edges("typescript", TypeScriptImports(grammars))


def _grammar(grammars: Mapping[str, Grammar], path: str) -> Grammar:
    return grammars["tsx" if path.endswith(TSX) else "typescript"]


class TypeScriptBindings(BindingScheme):
    id = "typescript"

    def __init__(self, grammars: Mapping[str, Grammar]) -> None:
        self.grammars = grammars

    def settings_problems(self, settings: Mapping[str, Any]) -> list[str]:
        problems = [f"unknown key {k!r}" for k in sorted(set(settings) - SETTINGS)]
        base: object = settings.get("base_url", ".")
        if not isinstance(base, str) or not _relative(base):
            problems.append('`base_url` is a relative directory, such as "."')
        paths: object = settings.get("paths", {})
        if not isinstance(paths, dict) or not all(
            isinstance(k, str)
            and k.count("*") <= 1
            and isinstance(v, list)
            and all(isinstance(t, str) and t.count("*") <= 1 for t in cast(list[object], v))
            for k, v in cast(dict[object, object], paths).items()
        ):
            problems.append(
                "`paths` maps patterns to lists of paths, each with at most one `*`, such as "
                '{ "@/*" = ["src/*"] }'
            )
        return problems

    # ---- definitions

    def definitions(self, file: SourceFile) -> Sequence[Definition] | Partial:
        module = _module(file.path)
        if module is None:
            return Partial((), f"{file.path} isn't a TypeScript or JavaScript file")
        tree = _grammar(self.grammars, file.path).parse(file.source)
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
        _Exports(module, file.path, found).read(tree.root)
        if tree.root.has_error:
            return Partial(found, f"{file.path} has syntax errors")
        return found

    # ---- resolving

    def resolve(self, symbol: str, index: DefinitionIndex) -> Resolution:
        module, _, export = symbol.partition("#")
        if not module or module.startswith("/") or "#" in export:
            return Resolution(
                Answer.NO, reason=f"{symbol!r} isn't `<module>[#<export>[.<member>]]`"
            )
        modules: list[Definition] = []
        for candidate in (module, f"{module}/index"):
            modules = [d for d in index.by_symbol(candidate) if d.kind == "module"]
            if modules:
                break
        if not modules:
            if index.incomplete:
                return Resolution(
                    Answer.UNKNOWN,
                    reason=f"no module {module}, but not every file could be read: "
                    + ", ".join(sorted(index.incomplete)),
                )
            return Resolution(Answer.NO, reason=f"no module {module}")
        if not export:
            return Resolution(Answer.YES, tuple(modules))
        found = index.by_symbol(f"{modules[0].symbol}#{export}")
        if found:
            return Resolution(Answer.YES, found)
        unread = sorted(m.file for m in modules if m.file in index.incomplete)
        if unread:
            return Resolution(Answer.UNKNOWN, reason="; ".join(index.incomplete[f] for f in unread))
        return Resolution(Answer.NO, reason=f"module {modules[0].symbol} exports no {export}")


class _Exports:
    """What a module exports, and the members of what it exports."""

    def __init__(self, module: str, path: str, found: list[Definition]) -> None:
        self.module = module
        self.path = path
        self.found = found
        self.seen = {module}

    def read(self, container: SyntaxNode, prefix: str = "", parent: str | None = None) -> None:
        parent = parent or self.module
        local = {name.text: (kind, node, name) for kind, node, name in _declared(container)}
        for statement in container.named_children:
            if statement.type != "export_statement" or statement.field("source") is not None:
                continue  # re-exports from another module are imports, not definitions
            declaration = statement.field("declaration")
            default = any(c.type == "default" for c in statement.children)
            if declaration is not None:
                for kind, node, name in _declared_by(declaration):
                    exported = "default" if default else name.text
                    self._add(prefix + exported, kind, statement, name, parent, node)
            elif default:
                value = statement.field("value") or statement
                self._add(prefix + "default", "default", statement, value, parent, None)
            for clause in (c for c in statement.named_children if c.type == "export_clause"):
                for specifier in clause.named_children:
                    name = specifier.field("name")
                    alias = specifier.field("alias") or name
                    if name is None or alias is None:
                        continue
                    kind, node, named = local.get(name.text, ("variable", specifier, name))
                    self._add(prefix + alias.text, kind, node, named, parent, node)

    def _add(
        self,
        export: str,
        kind: str,
        node: SyntaxNode,
        name: SyntaxNode,
        parent: str,
        declaration: SyntaxNode | None,
    ) -> None:
        symbol = f"{self.module}#{export}"
        if symbol in self.seen:
            return  # declared twice, or overloaded: the first one stands for it
        self.seen.add(symbol)
        self.found.append(Definition(symbol, kind, self.path, node.range, name.range, parent))
        if declaration is None:
            return
        body = declaration.field("body")
        if body is None:
            return
        if kind == "class":
            for member in body.named_children:
                member_name = member.field("name")
                if member.type in MEMBERS and member_name is not None:
                    member_symbol = f"{symbol}.{member_name.text}"
                    if member_symbol not in self.seen:
                        self.seen.add(member_symbol)
                        self.found.append(
                            Definition(
                                member_symbol,
                                MEMBERS[member.type],
                                self.path,
                                member.range,
                                member_name.range,
                                symbol,
                            )
                        )
        elif kind == "namespace":
            self.read(body, f"{export}.", symbol)


def _declared(container: SyntaxNode) -> list[tuple[str, SyntaxNode, SyntaxNode]]:
    """The names a block declares, with their kind, declaration and name node."""
    found: list[tuple[str, SyntaxNode, SyntaxNode]] = []
    for statement in container.named_children:
        if statement.type == "export_statement":
            declaration = statement.field("declaration")
            if declaration is not None:
                found += _declared_by(declaration)
        elif statement.type == "ambient_declaration":
            for inner in statement.named_children:
                found += _declared_by(inner)
        else:
            found += _declared_by(statement)
    return found


def _declared_by(node: SyntaxNode) -> list[tuple[str, SyntaxNode, SyntaxNode]]:
    if node.type in DECLARATIONS:
        name = node.field("name")
        return [] if name is None else [(DECLARATIONS[node.type], node, name)]
    if node.type in VARIABLES:
        found: list[tuple[str, SyntaxNode, SyntaxNode]] = []
        for declarator in node.named_children:
            name = declarator.field("name") if declarator.type == "variable_declarator" else None
            if name is not None and name.type == "identifier":
                found.append(("variable", declarator, name))
        return found
    return []


# ---- imports


class TypeScriptImports(EdgeScheme):
    id = "typescript"

    def __init__(self, grammars: Mapping[str, Grammar]) -> None:
        self.grammars = grammars

    def imports(self, file: SourceFile) -> list[Import]:
        module = _module(file.path)
        if module is None:
            raise LookupError(f"{file.path} isn't a TypeScript or JavaScript file")
        tree = _grammar(self.grammars, file.path).parse(file.source)
        found: list[Import] = []
        _Imports(module, file.path, file.settings, found).walk(tree.root, module, "load")
        return found


class _Imports:
    def __init__(
        self, module: str, path: str, settings: Mapping[str, Any], found: list[Import]
    ) -> None:
        self.module = module
        self.directory = posixpath.dirname(path)
        self.settings = settings
        self.found = found

    def walk(self, node: SyntaxNode, source: str, phase: str, prefix: str = "") -> None:
        """`source` is the definition imports here are from; `prefix`, the namespace exports
        here are in."""
        for child in node.named_children:
            if child.type == "import_statement":
                self._import(child, source, phase)
            elif child.type == "export_statement" and child.field("source") is not None:
                self._reexport(child, source, phase)
            elif child.type == "export_statement" and source == self.module:
                self._exported(child, phase, prefix)
            elif child.type == "call_expression" and (call := _call(child)) is not None:
                specifier, dynamic = call
                modules = self._modules(specifier)
                self._add(source, modules, specifier, child, "run" if dynamic else phase)
                self.walk(child, source, phase, prefix)
            elif child.type in FUNCTIONS:
                self.walk(child, source, "run", prefix)
            else:
                self.walk(child, source, phase, prefix)

    def _exported(self, statement: SyntaxNode, phase: str, prefix: str) -> None:
        """What an export declares is the source of the imports inside it, as the
        definitions name it."""
        default = any(c.type == "default" for c in statement.children)
        for inner in statement.named_children:
            name = inner.field("name")
            exported = "default" if default else (name.text if name is not None else None)
            symbol = f"{self.module}#{prefix}{exported}"
            classes = ("class_declaration", "abstract_class_declaration")
            if exported is not None and inner.type in classes:
                self._class(inner, symbol, phase)
            elif exported is not None and inner.type in FUNCTIONS:
                self.walk(inner, symbol, "run", prefix)
            elif inner.type == "internal_module" and name is not None and not default:
                self.walk(inner, self.module, phase, f"{prefix}{name.text}.")
            elif inner.type in VARIABLES and not default:
                for declarator in inner.named_children:
                    named, value = declarator.field("name"), declarator.field("value")
                    if named is not None and value is not None and value.type in FUNCTIONS:
                        self.walk(value, f"{self.module}#{prefix}{named.text}", "run", prefix)
                    else:
                        self.walk(declarator, self.module, phase, prefix)
            else:
                self.walk(inner, self.module, phase, prefix)

    def _class(self, node: SyntaxNode, symbol: str, phase: str) -> None:
        body = node.field("body")
        for child in node.named_children:
            if child != body:
                self.walk(child, symbol, phase)
        for member in body.named_children if body is not None else ():
            name = member.field("name")
            within = f"{symbol}.{name.text}" if member.type in MEMBERS and name else symbol
            self.walk(member, within, "run")  # bodies and initializers run later

    def _import(self, node: SyntaxNode, source: str, phase: str) -> None:
        phase = "build" if any(c.type == "type" for c in node.children) else phase
        require = next((c for c in node.named_children if c.type == "import_require_clause"), None)
        written = node.field("source") or (require.field("source") if require else None)
        if written is None:
            return
        specifier = _string(written)
        modules = self._modules(specifier)
        clause = next((c for c in node.named_children if c.type == "import_clause"), None)
        names: list[str] = []
        for part in clause.named_children if clause is not None else ():
            if part.type == "identifier":
                names.append("default")
            elif part.type == "named_imports":
                for item in part.named_children:
                    name = item.field("name")
                    if item.type == "import_specifier" and name is not None:
                        names.append(name.text)
        if not names:  # a namespace, `require`, or only for its effects
            self._add(source, modules, specifier, node, phase)
        for name in names:
            self._add(source, _named(modules, name), specifier, node, phase)

    def _reexport(self, node: SyntaxNode, source: str, phase: str) -> None:
        written = node.field("source")
        assert written is not None
        specifier = _string(written)
        phase = "build" if any(c.type == "type" for c in node.children) else phase
        modules = self._modules(specifier)
        clause = next((c for c in node.named_children if c.type == "export_clause"), None)
        names = [
            name.text
            for item in (clause.named_children if clause is not None else ())
            if (name := item.field("name")) is not None
        ]
        if not names:  # `export * from`, `export * as ns from`
            self._add(source, modules, specifier, node, phase)
        for name in names:
            self._add(source, _named(modules, name), specifier, node, phase)

    def _modules(self, specifier: str) -> tuple[str, ...]:
        """The modules a specifier may name, most likely first: with a `.js`-style extension
        read as the module it compiles from. A module path also names its directory's
        `index`, which resolving a symbol tries itself."""
        if specifier.startswith(("./", "../")) or specifier in (".", ".."):
            bases = [posixpath.join(self.directory, specifier)]
        else:
            bases = _mapped(specifier, self.settings)
        found: list[str] = []
        for base in bases:
            normal = posixpath.normpath(base)
            if normal == ".." or normal.startswith(("../", "/")):
                continue  # outside the project
            found.append(_module(normal) or normal)
        return tuple(dict.fromkeys(found))

    def _add(
        self, source: str, targets: tuple[str, ...], specifier: str, node: SyntaxNode, phase: str
    ) -> None:
        self.found.append(Import(source, targets, specifier, node.range, cast(Any, phase)))


def _call(node: SyntaxNode) -> tuple[str, bool] | None:
    """`require("x")` or `import("x")`: the specifier, and whether it is dynamic."""
    function = node.field("function")
    arguments = node.field("arguments")
    if function is None or arguments is None:
        return None
    first = next(iter(arguments.named_children), None)
    if first is None or first.type != "string":
        return None
    if function.type == "import":
        return _string(first), True
    if function.type == "identifier" and function.text == "require":
        return _string(first), False
    return None


def _named(modules: tuple[str, ...], name: str) -> tuple[str, ...]:
    """What importing `name` from one of `modules` may name: the export, then the module,
    for a name the module only re-exports."""
    return (*(f"{m}#{name}" for m in modules), *modules)


def _mapped(specifier: str, settings: Mapping[str, Any]) -> list[str]:
    """A non-relative specifier through `paths`, then `base_url`; none for a package."""
    base: object = settings.get("base_url")
    paths: object = settings.get("paths", {})
    root = base if isinstance(base, str) and _relative(base) else "."
    found: list[str] = []
    if isinstance(paths, dict):
        for pattern, targets in cast(dict[str, object], paths).items():
            if not isinstance(targets, list):
                continue
            head, star, tail = pattern.partition("*")
            if star and specifier.startswith(head) and specifier.endswith(tail):
                matched = specifier[len(head) : len(specifier) - len(tail)]
            elif not star and specifier == pattern:
                matched = ""
            else:
                continue
            for target in cast(list[object], targets):
                if isinstance(target, str):
                    found.append(posixpath.join(root, target.replace("*", matched, 1)))
    if not found and isinstance(base, str) and _relative(base):
        found.append(posixpath.join(base, specifier))
    return found


def _string(node: SyntaxNode) -> str:
    text = node.text
    return text[1:-1] if len(text) >= 2 and text[0] in "\"'`" else text


def _module(path: str) -> str | None:
    """A file's module: its path without its extension; None for another kind of file."""
    for extension in EXTENSIONS:
        if path.endswith(extension) and len(path) > len(extension):
            return path[: -len(extension)]
    return None


def _relative(path: object) -> bool:
    return isinstance(path, str) and not path.startswith("/") and ".." not in path.split("/")
