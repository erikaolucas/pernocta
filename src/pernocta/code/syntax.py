"""Syntax trees and queries, as pack code sees them (pack-api.md §8).

Pack code may import only `pernocta.packapi` (ADR 0014 §7), so it reaches Tree-sitter
through these wrappers. Positions are given as ADR 0020 §6 says: lines and columns count
from 1, columns in Unicode code points, and a range's end is the position just after its
last character.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import tree_sitter

from pernocta.code import grammars


@dataclass(frozen=True, slots=True, order=True)
class Position:
    line: int  # from 1
    column: int  # from 1, in code points


@dataclass(frozen=True, slots=True)
class Range:
    start: Position
    end: Position  # just after the last character

    def contains(self, other: Range) -> bool:
        return self.start <= other.start and other.end <= self.end


class Grammar:
    """One grammar a pack's domains declare, loaded the first time it is used.

    Every method raises `LookupError` while the grammar isn't fetched; pernocta turns that,
    like any failure in pack code, into an unknown answer (pack-api.md §5).
    """

    def __init__(self, name: str, refusal: str | None = None) -> None:
        self.name = name
        self._refusal = refusal
        # Loaded per grammar source: pack code outlives a session's choice of grammars.
        self._loaded: tuple[grammars.GrammarSource, tree_sitter.Language] | None = None

    def _load(self) -> tree_sitter.Language:
        if self._refusal is not None:
            raise grammars.GrammarUnavailable(self._refusal)
        source = grammars.current()
        if self._loaded is None or self._loaded[0] is not source:
            self._loaded = (source, source.load(self.name))
        return self._loaded[1]

    @property
    def available(self) -> bool:
        if self._refusal is not None:
            return False
        try:
            self._load()
        except grammars.GrammarUnavailable:
            return False
        return True

    def parse(self, source: bytes | str) -> SyntaxTree:
        """The syntax tree of `source` (UTF-8 if bytes)."""
        data = source.encode("utf-8") if isinstance(source, str) else source
        tree = tree_sitter.Parser(self._load()).parse(data)
        return SyntaxTree(tree, data)

    def query(self, text: str) -> Query:
        """A Tree-sitter query (`.scm` syntax). Raises ValueError if it isn't valid."""
        try:
            return Query(tree_sitter.Query(self._load(), text))
        except tree_sitter.QueryError as error:
            raise ValueError(f"not a valid query for {self.name}: {error}") from error


class SyntaxTree:
    def __init__(self, tree: tree_sitter.Tree, source: bytes) -> None:
        self._tree = tree
        self.source = source

    @property
    def root(self) -> SyntaxNode:
        return SyntaxNode(self._tree.root_node, self)

    def position(self, byte: int) -> Position:
        """The line and code-point column of a byte offset."""
        line_start = self.source.rfind(b"\n", 0, byte) + 1
        line = self.source.count(b"\n", 0, byte) + 1
        column = len(self.source[line_start:byte].decode("utf-8", errors="replace")) + 1
        return Position(line, column)


class SyntaxNode:
    """A node of a syntax tree. Two nodes are equal when they are the same node."""

    __slots__ = ("_node", "_tree")

    def __init__(self, node: tree_sitter.Node, tree: SyntaxTree) -> None:
        self._node = node
        self._tree = tree

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SyntaxNode):
            return NotImplemented
        return self._tree is other._tree and self._node.id == other._node.id

    def __hash__(self) -> int:
        return hash((id(self._tree), self._node.id))

    def __repr__(self) -> str:
        start = self.range.start
        return f"SyntaxNode({self.type} at {start.line}:{start.column})"

    @property
    def type(self) -> str:
        return self._node.type

    @property
    def is_named(self) -> bool:
        return self._node.is_named

    @property
    def has_error(self) -> bool:
        """Whether the node, or anything inside it, is a syntax error or a missing token."""
        return self._node.has_error

    @property
    def text(self) -> str:
        return self._tree.source[self._node.start_byte : self._node.end_byte].decode(
            "utf-8", errors="replace"
        )

    @property
    def range(self) -> Range:
        return Range(
            self._tree.position(self._node.start_byte), self._tree.position(self._node.end_byte)
        )

    @property
    def byte_range(self) -> tuple[int, int]:
        return self._node.start_byte, self._node.end_byte

    @property
    def parent(self) -> SyntaxNode | None:
        parent = self._node.parent
        return None if parent is None else SyntaxNode(parent, self._tree)

    @property
    def children(self) -> tuple[SyntaxNode, ...]:
        return tuple(SyntaxNode(c, self._tree) for c in self._node.children)

    @property
    def named_children(self) -> tuple[SyntaxNode, ...]:
        return tuple(SyntaxNode(c, self._tree) for c in self._node.named_children)

    def field(self, name: str) -> SyntaxNode | None:
        """The child in the grammar's field `name`, if it has one."""
        child = self._node.child_by_field_name(name)
        return None if child is None else SyntaxNode(child, self._tree)

    def fields(self, name: str) -> tuple[SyntaxNode, ...]:
        return tuple(SyntaxNode(c, self._tree) for c in self._node.children_by_field_name(name))


@dataclass(frozen=True)
class Match:
    pattern: int  # which pattern of the query, from 0
    captures: Mapping[str, tuple[SyntaxNode, ...]]  # capture name → nodes, in document order


class Query:
    def __init__(self, query: tree_sitter.Query) -> None:
        self._query = query

    def matches(self, node: SyntaxNode) -> tuple[Match, ...]:
        """Every match of the query inside `node`, in document order."""
        tree = node._tree  # pyright: ignore[reportPrivateUsage]
        found: list[Match] = []
        cursor = tree_sitter.QueryCursor(self._query)
        raw: list[tuple[int, dict[str, list[Any]]]] = cursor.matches(node._node)  # pyright: ignore[reportPrivateUsage]
        for pattern, captures in raw:
            found.append(
                Match(
                    pattern,
                    {
                        name: tuple(SyntaxNode(n, tree) for n in nodes)
                        for name, nodes in sorted(captures.items())
                    },
                )
            )
        return tuple(found)

    def captures(self, node: SyntaxNode) -> tuple[tuple[str, SyntaxNode], ...]:
        """Every capture inside `node`, by name, in document order."""
        tree = node._tree  # pyright: ignore[reportPrivateUsage]
        cursor = tree_sitter.QueryCursor(self._query)
        raw: dict[str, list[Any]] = cursor.captures(node._node)  # pyright: ignore[reportPrivateUsage]
        pairs = [(name, SyntaxNode(n, tree)) for name, nodes in raw.items() for n in nodes]
        return tuple(sorted(pairs, key=lambda pair: (pair[1].byte_range, pair[0])))
