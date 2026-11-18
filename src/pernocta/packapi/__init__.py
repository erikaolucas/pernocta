"""The pack API, version 0.1.0: all that pack code may import from pernocta (ADR 0014 §7,
ADR 0035).

A pack's entry function, named in `pack.toml` as `[code] entry = "<module>:<function>"`
with `api = "0.1.0"`, receives a `Registrar` and registers an implementation for each capability
its `domains.toml` declares:

    from pernocta.packapi import Registrar

    def register(pack: Registrar) -> None:
        pack.set_domain("example.sizes", Sizes())        # a Domain
        pack.version_scheme("example.version", Dotted())  # a KeyScheme

A pack whose domains declare `grammars` reads code with them: `pack.grammar("python")`
gives a `Grammar`, which parses source into a `SyntaxTree` and compiles Tree-sitter
queries (pack-api.md §8). A language pack registers a `BindingScheme` for its binding
domain with `pack.binding(name, scheme)` (pack-api.md §9), and an `EdgeScheme`, which lists
each file's `Import`s, with `pack.edges(name, scheme)` (pack-api.md §10).

Pack code imports only the standard library (without networking, processes, native code or
dynamic imports), this module, and its own modules by relative import. See
docs/spec/pack-api.md. `pernocta.packapi.testing` checks a pack's domains for pack authors'
own tests.
"""

from pernocta.code.bindings import (
    BindingScheme,
    Definition,
    DefinitionIndex,
    Partial,
    Resolution,
    SourceFile,
)
from pernocta.code.edges import EdgeScheme, Import
from pernocta.code.syntax import Grammar, Match, Position, Query, Range, SyntaxNode, SyntaxTree
from pernocta.registry.code import API_VERSION, Registrar
from pernocta.sets.domain import Domain
from pernocta.sets.finite import FinitePoset
from pernocta.sets.logic import Answer
from pernocta.sets.ranges import KeyScheme, RangeDomain

__all__ = [
    "API_VERSION",
    "Answer",
    "BindingScheme",
    "Definition",
    "DefinitionIndex",
    "Domain",
    "EdgeScheme",
    "FinitePoset",
    "Grammar",
    "Import",
    "KeyScheme",
    "Match",
    "Partial",
    "Position",
    "Query",
    "Range",
    "RangeDomain",
    "Registrar",
    "Resolution",
    "SourceFile",
    "SyntaxNode",
    "SyntaxTree",
]
