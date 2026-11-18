"""Pack code (ADR 0014 §7): checking it, loading it, the registrar, and guarding every call.

| Code | Finding |
|---|---|
| K11 | A declared capability without an implementation: its values are unknown (info) |
| K12 | Pack code that can't be used (error): a forbidden import, an unsupported API |
|     | version, a failed import or entry function, or a wrong registration |
| K15 | A domain's grammar that pernocta doesn't have (error), or that isn't fetched |
|     | (warning): what the pack reads with it is unknown |

Python can't be sandboxed, so the import policy is a check, not security: trust is decided
when a pack is installed. It keeps packs to the standard library and `pernocta.packapi`,
away from the network, processes and pernocta's internals, and so deterministic (P7).
"""

from __future__ import annotations

import ast
import importlib
import importlib.machinery
import importlib.util
import sys
import types
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from pernocta import files
from pernocta.code import grammars
from pernocta.code.bindings import (
    BindingScheme,
    Definition,
    DefinitionIndex,
    Partial,
    Resolution,
    SourceFile,
)
from pernocta.code.edges import EdgeScheme, Import
from pernocta.code.syntax import Grammar
from pernocta.model.records import Capability, DomainDef
from pernocta.problems import Finding, Location, Severity
from pernocta.registry.lock import tree_hash
from pernocta.sets.domain import Domain, DomainFailure
from pernocta.sets.logic import Answer
from pernocta.sets.ranges import KeyScheme, RangeDomain
from pernocta.store.packs import CODE_DIR, Pack

API_VERSION = "0.1.0"  # the pack API (pack-api.md, ADR 0035)
PACKAGE = "pernocta_packs"
PUBLIC_API = "pernocta.packapi"
# Standard-library modules pack code may not import: networking, processes, native code,
# and dynamic importing.
DENIED = frozenset(
    {
        "asyncio",
        "concurrent",
        "ctypes",
        "ftplib",
        "http",
        "imaplib",
        "importlib",
        "multiprocessing",
        "poplib",
        "smtplib",
        "socket",
        "socketserver",
        "ssl",
        "subprocess",
        "telnetlib",
        "urllib",
        "webbrowser",
        "xmlrpc",
    }
)


# ---- the import policy


def import_problems(code_dir: Path) -> list[str]:
    """Imports in the pack's `.py` files that the policy refuses, found without running them."""
    problems: list[str] = []
    sources: list[Path] = []
    for directory, subdirectories, names in files.walk(code_dir):
        if "__pycache__" in subdirectories:
            subdirectories.remove("__pycache__")
        sources += [directory / name for name in names if name.endswith(".py")]
    for path in sorted(sources):
        shown = path.relative_to(code_dir.parent).as_posix()
        try:
            tree = ast.parse(files.read_bytes(path), filename=shown)
        except (SyntaxError, ValueError) as error:
            problems.append(f"{shown}: not valid Python: {error}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules = [node.module]
            else:
                continue
            for module in modules:
                if (reason := _refused(module)) is not None:
                    problems.append(f"{shown}:{node.lineno}: imports {module}, {reason}")
    return problems


def _refused(module: str) -> str | None:
    root = module.split(".", 1)[0]
    if module == PUBLIC_API:
        return None
    if root == "pernocta":
        return f"which is pernocta's internals: packs use only {PUBLIC_API}"
    if root in DENIED:
        return "which packs may not use (networking, processes, native code or dynamic imports)"
    if root not in sys.stdlib_module_names:
        return "which isn't in the standard library"
    return None


# ---- the registrar

_BASE_RESOLVE: Any = vars(Domain)["resolve"]  # a domain that overrides it reads type sources


class Registrar:
    """What a pack's entry function receives, to register its implementations."""

    def __init__(self, pack_id: str, declared: Mapping[str, DomainDef]) -> None:
        self._pack_id = pack_id
        self._declared = declared
        self.domains: dict[str, Domain[Any]] = {}
        self.bindings: dict[str, BindingScheme] = {}
        self.edge_schemes: dict[str, EdgeScheme] = {}
        self.provided: dict[str, set[Capability]] = {}
        self.problems: list[str] = []
        self._grammars: dict[str, Grammar] = {}

    def grammar(self, name: str) -> Grammar:
        """The Tree-sitter grammar `name`, which one of the pack's domains declares. It is
        loaded when first used, and raises LookupError while it isn't fetched."""
        if name not in self._grammars:
            declared = {g for d in self._declared.values() for g in d.grammars}
            refusal = None
            if name not in declared:
                refusal = f"uses grammar {name!r}, which no domain in domains.toml declares"
                self.problems.append(refusal)
            self._grammars[name] = Grammar(name, refusal)
        return self._grammars[name]

    def set_domain(self, name: str, domain: Domain[Any]) -> None:
        """A set algebra over the domain's values. If the domain overrides `resolve`, it also
        reads type sources."""
        if not self._accept(name, "set", domain, Domain):
            return
        if getattr(domain, "id", None) != name:
            self.problems.append(
                f"registers domain {name!r} with an object whose id is "
                f"{getattr(domain, 'id', None)!r}"
            )
            return
        provided: set[Capability] = {"set"}
        if cast(Any, type(domain)).resolve is not _BASE_RESOLVE:
            provided.add("type_source")
        self._keep(name, domain, provided)

    def version_scheme(self, name: str, scheme: KeyScheme[Any]) -> None:
        """How the domain's versions are read and ordered; the core supplies the ranges."""
        if self._accept(name, "version_scheme", scheme, KeyScheme):
            self._keep(name, RangeDomain(name, scheme), {"version_scheme", "set"})

    def binding(self, name: str, scheme: BindingScheme) -> None:
        """How the domain's bindings name code: listing definitions, resolving symbols and
        containment (ADR 0020 §2)."""
        if not self._accept(name, "binding", scheme, BindingScheme):
            return
        if getattr(scheme, "id", None) != name:
            self.problems.append(
                f"registers binding {name!r} with an object whose id is "
                f"{getattr(scheme, 'id', None)!r}"
            )
            return
        self.bindings[name] = scheme
        self.provided.setdefault(name, set()).add("binding")

    def edges(self, name: str, scheme: EdgeScheme) -> None:
        """The imports in the domain's files, from the module or definition that imports to
        the symbols it names (ADR 0030 §2)."""
        if not self._accept(name, "edges", scheme, EdgeScheme):
            return
        if getattr(scheme, "id", None) != name:
            self.problems.append(
                f"registers edges {name!r} with an object whose id is "
                f"{getattr(scheme, 'id', None)!r}"
            )
            return
        self.edge_schemes[name] = scheme
        self.provided.setdefault(name, set()).add("edges")

    def _accept(self, name: str, capability: Capability, value: object, cls: type) -> bool:
        declared = self._declared.get(name)
        if declared is None:
            self.problems.append(f"registers {name!r}, which domains.toml doesn't declare")
        elif capability not in declared.capabilities:
            self.problems.append(
                f"registers {name!r} as a {capability}, which domains.toml doesn't declare"
            )
        elif name in {"binding": self.bindings, "edges": self.edge_schemes}.get(
            capability, self.domains
        ):
            self.problems.append(f"registers {name!r} twice")
        elif not isinstance(value, cls):
            self.problems.append(
                f"registers {name!r} with a {type(value).__name__}, not a {cls.__name__}"
            )
        else:
            return True
        return False

    def _keep(self, name: str, domain: Domain[Any], provided: set[Capability]) -> None:
        self.domains[name] = domain
        self.provided.setdefault(name, set()).update(
            provided & set(self._declared[name].capabilities)
        )


# ---- guarding calls into pack code


class Guarded(Domain[Any]):
    """A pack's domain, with every failure turned into DomainFailure (an unknown answer)."""

    def __init__(self, inner: Domain[Any], owner: str) -> None:
        self.inner = inner
        self.id = inner.id
        self._owner = owner

    def _call(self, method: str, *args: Any, passes: tuple[type[Exception], ...] = ()) -> Any:
        try:
            return getattr(self.inner, method)(*args)
        except passes:
            raise
        except Exception as error:
            raise DomainFailure(
                f"pack {self._owner} raised {type(error).__name__} in {self.id}.{method}: {error}"
            ) from error

    def _answer(self, method: str, *args: Any) -> Answer:
        result = self._call(method, *args)
        if not isinstance(result, Answer):
            raise DomainFailure(f"pack {self._owner}: {self.id}.{method} didn't return an Answer")
        return result

    def top(self) -> Any:
        return self._call("top")

    def bottom(self) -> Any:
        return self._call("bottom")

    def meet(self, a: Any, b: Any) -> Any:
        return self._call("meet", a, b)

    def join(self, a: Any, b: Any) -> Any:
        return self._call("join", a, b)

    def leq(self, a: Any, b: Any) -> Answer:
        return self._answer("leq", a, b)

    def is_empty(self, a: Any) -> Answer:
        return self._answer("is_empty", a)

    def parse(self, text: str) -> Any:
        return self._call("parse", text, passes=(ValueError,))

    def render(self, value: Any) -> str:
        return self._call("render", value)

    def witness(self, a: Any, b: Any) -> str | None:
        return self._call("witness", a, b)

    def atoms(self, value: Any) -> list[Any] | None:
        return self._call("atoms", value)

    def implements(self, value: Any, name: str) -> Answer:
        return self._answer("implements", value, name)

    def resolve(self, root: Path, path: str, fragment: str) -> Any:
        expected = (ValueError, LookupError, OSError)
        return self._call("resolve", root, path, fragment, passes=expected)


class GuardedBinding(BindingScheme):
    """A pack's binding scheme, with every failure turned into DomainFailure."""

    def __init__(self, inner: BindingScheme, owner: str) -> None:
        self.inner = inner
        self.id = inner.id
        self.owner = owner

    def _call(self, method: str, *args: Any, passes: tuple[type[Exception], ...] = ()) -> Any:
        try:
            return getattr(self.inner, method)(*args)
        except passes:
            raise
        except Exception as error:
            raise DomainFailure(
                f"pack {self.owner} raised {type(error).__name__} in {self.id}.{method}: {error}"
            ) from error

    def settings_problems(self, settings: Mapping[str, Any]) -> list[str]:
        problems: object = self._call("settings_problems", settings)
        if not isinstance(problems, list) or not all(
            isinstance(p, str) for p in cast(list[object], problems)
        ):
            raise DomainFailure(
                f"pack {self.owner}: {self.id}.settings_problems didn't return strings"
            )
        return cast(list[str], problems)

    def definitions(self, file: SourceFile) -> Sequence[Definition] | Partial:
        found = self._call("definitions", file, passes=(LookupError,))
        items = found.definitions if isinstance(found, Partial) else found
        if not isinstance(items, Sequence) or not all(
            isinstance(d, Definition) and d.file == file.path for d in cast(Sequence[object], items)
        ):
            raise DomainFailure(
                f"pack {self.owner}: {self.id}.definitions didn't return definitions of {file.path}"
            )
        return cast(Sequence[Definition] | Partial, found)

    def resolve(self, symbol: str, index: DefinitionIndex) -> Resolution:
        found: object = self._call("resolve", symbol, index)
        if not isinstance(found, Resolution) or not isinstance(cast(object, found.answer), Answer):
            raise DomainFailure(f"pack {self.owner}: {self.id}.resolve didn't return a Resolution")
        return found

    def contains(self, outer: Definition, inner: Definition) -> Answer:
        found = self._call("contains", outer, inner)
        if not isinstance(found, Answer):
            raise DomainFailure(f"pack {self.owner}: {self.id}.contains didn't return an Answer")
        return found


# ---- loading


class GuardedEdges(EdgeScheme):
    """A pack's edge scheme, with every failure turned into DomainFailure."""

    def __init__(self, inner: EdgeScheme, owner: str) -> None:
        self.inner = inner
        self.id = inner.id
        self.owner = owner

    def imports(self, file: SourceFile) -> Sequence[Import]:
        try:
            found = cast(object, self.inner.imports(file))
        except LookupError:
            raise
        except Exception as error:
            raise DomainFailure(
                f"pack {self.owner} raised {type(error).__name__} in {self.id}.imports: {error}"
            ) from error
        if not isinstance(found, Sequence) or not all(
            isinstance(i, Import)
            and isinstance(cast(object, i.targets), tuple)
            and all(isinstance(t, str) for t in cast(tuple[object, ...], i.targets))
            for i in cast(Sequence[object], found)
        ):
            raise DomainFailure(f"pack {self.owner}: {self.id}.imports didn't return imports")
        return cast(Sequence[Import], found)


@dataclass(frozen=True)
class CodeResult:
    implementations: Mapping[str, Domain[Any]]  # domain name → guarded implementation
    findings: tuple[Finding, ...] = ()
    bindings: Mapping[str, GuardedBinding] = field(default_factory=dict[str, GuardedBinding])
    edges: Mapping[str, GuardedEdges] = field(default_factory=dict[str, "GuardedEdges"])


_loaded: dict[str, Registrar] = {}  # package name → what its entry function registered


def load_code(pack: Pack) -> CodeResult:
    """Load a pack's code, if it has any, and report what its domains lack (K11, K12)."""
    manifest = pack.manifest
    where = Location(file=pack.display / CODE_DIR)
    findings: list[Finding] = []
    registrar = Registrar(manifest.id, pack.domains)
    if manifest.code is not None:
        try:
            registrar = _register(pack)
        except _Unusable as unusable:
            findings.append(Finding("K12", Severity.ERROR, str(unusable), where))
            registrar = Registrar(manifest.id, pack.domains)
        findings.extend(
            Finding("K12", Severity.ERROR, f"pack {manifest.id}'s code {problem}", where)
            for problem in registrar.problems
        )
    findings.extend(_grammar_findings(pack))
    for name, declared in sorted(pack.domains.items()):
        provided = registrar.provided.get(name, set())
        for capability in sorted(declared.capabilities - provided):
            why = "the pack provides no implementation"
            findings.append(
                Finding(
                    "K11",
                    Severity.INFO,
                    f"domain {name!r} declares {capability!r}, but {why}: its values are unknown",
                    pack.locations.get(("domain", name), Location(record=name)),
                )
            )
    implementations = {
        name: Guarded(domain, manifest.id) for name, domain in sorted(registrar.domains.items())
    }
    bindings = {
        name: GuardedBinding(scheme, manifest.id)
        for name, scheme in sorted(registrar.bindings.items())
    }
    edges = {
        name: GuardedEdges(scheme, manifest.id)
        for name, scheme in sorted(registrar.edge_schemes.items())
    }
    return CodeResult(implementations, tuple(findings), bindings, edges)


def _grammar_findings(pack: Pack) -> list[Finding]:
    """K15: grammars the pack's domains declare that can't be loaded now (ADR 0020 §1)."""
    findings: list[Finding] = []
    if all(not d.grammars for d in pack.domains.values()):
        return findings
    available = grammars.current().available()
    for name, declared in sorted(pack.domains.items()):
        for grammar in sorted(declared.grammars - available):
            where = pack.locations.get(("domain", name), Location(record=name))
            where = Location(where.file, where.line, name, "grammars")
            if grammar not in grammars.GRAMMAR_NAMES:
                findings.append(
                    Finding(
                        "K15",
                        Severity.ERROR,
                        f"domain {name!r} reads grammar {grammar!r}, which pernocta doesn't have "
                        f"(tree-sitter-language-pack {grammars.PACKAGE_VERSION}): what it reads "
                        "is unknown",
                        where,
                    )
                )
            else:
                findings.append(
                    Finding(
                        "K15",
                        Severity.WARNING,
                        f"domain {name!r} reads grammar {grammar!r}, which isn't fetched, so what "
                        "it reads is unknown: `pernocta pack fetch` fetches it",
                        where,
                    )
                )
    return findings


class _Unusable(Exception):
    pass


def _register(pack: Pack) -> Registrar:
    manifest = pack.manifest
    assert manifest.code is not None
    if manifest.code.api != API_VERSION:
        raise _Unusable(
            f"pack {manifest.id} uses pack API {manifest.code.api}; this pernocta implements "
            f"only {API_VERSION} (ADR 0035)"
        )
    code_dir = pack.root / CODE_DIR
    if problems := import_problems(code_dir):
        raise _Unusable(f"pack {manifest.id}'s code is not loaded: " + "; ".join(problems))
    package = f"{PACKAGE}.{manifest.id}_{tree_hash(pack.root).removeprefix('sha256:')[:12]}"
    if package in _loaded:
        return _loaded[package]
    module_name, function_name = manifest.code.entry.split(":")
    try:
        entry = _import(package, code_dir, module_name, function_name)
    except Exception as error:
        _forget(package)
        raise _Unusable(
            f"pack {manifest.id}'s code failed to load: {type(error).__name__}: {error}"
        ) from error
    registrar = Registrar(manifest.id, pack.domains)
    try:
        entry(registrar)
    except Exception as error:
        raise _Unusable(
            f"pack {manifest.id}'s {manifest.code.entry} raised {type(error).__name__}: {error}"
        ) from error
    _loaded[package] = registrar
    return registrar


def _import(
    package: str, code_dir: Path, module_name: str, function_name: str
) -> Callable[[Registrar], object]:
    if PACKAGE not in sys.modules:
        namespace = types.ModuleType(PACKAGE)
        namespace.__path__ = []
        sys.modules[PACKAGE] = namespace
    writes_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # pernocta never writes into pack directories
    try:
        if package not in sys.modules:
            init = code_dir / "__init__.py"
            locations = [str(code_dir)]
            if init.is_file():
                spec = importlib.util.spec_from_file_location(
                    package, init, submodule_search_locations=locations
                )
            else:
                spec = importlib.machinery.ModuleSpec(package, None, is_package=True)
                spec.submodule_search_locations = locations
            assert spec is not None
            module = importlib.util.module_from_spec(spec)
            sys.modules[package] = module
            if spec.loader is not None:
                spec.loader.exec_module(module)
        entry_module = importlib.import_module(f"{package}.{module_name}")
    finally:
        sys.dont_write_bytecode = writes_bytecode
    entry = getattr(entry_module, function_name, None)
    if not callable(entry):
        raise AttributeError(f"{module_name} has no function {function_name}")
    return entry


def _forget(package: str) -> None:
    for name in [n for n in sys.modules if n == package or n.startswith(package + ".")]:
        del sys.modules[name]
