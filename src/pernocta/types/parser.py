"""Parse type expressions (types.md §2.2).

Inside an expression, a domain value's text runs until the first whitespace, `|`, `&` or
`,` outside brackets and double-quoted strings, or an unmatched `)` or `}`. So
`json:{"type":"integer"}` and `python.symbol:pydantic:BaseModel` need no quoting. A `*`
directly after domain text belongs to the text; write `(json:…)*` for a collection.
"""

from __future__ import annotations

import re

from pernocta.model.names import REGISTRY_NAME
from pernocta.types.ast import (
    ANY,
    NOTHING,
    DomainRef,
    DomainValue,
    Named,
    TypeExpr,
    exactly,
    intersection,
    star,
    union,
)
from pernocta.vocabulary import ANY_TYPE, NOTHING_TYPE, PROJECT

_NAME = re.compile(REGISTRY_NAME)
_STOPS = frozenset("|&,")
_OPENERS, _CLOSERS = "([{", ")]}"


class TypeSyntaxError(ValueError):
    def __init__(self, message: str, text: str, position: int) -> None:
        super().__init__(f"{message} at position {position} in {text!r}")
        self.text = text
        self.position = position


def parse_type(text: str, owner: str = PROJECT) -> TypeExpr:
    """Parse a type expression. `owner` is the project or pack whose file holds it."""
    parser = _Parser(text, owner)
    expr = parser.alternative()
    parser.skip_space()
    if parser.position != len(text):
        raise parser.error("unexpected text")
    return expr


class _Parser:
    def __init__(self, text: str, owner: str = PROJECT) -> None:
        self.owner = owner
        self.text = text
        self.position = 0

    def error(self, message: str) -> TypeSyntaxError:
        return TypeSyntaxError(message, self.text, self.position)

    def skip_space(self) -> None:
        while self.position < len(self.text) and self.text[self.position].isspace():
            self.position += 1

    def peek(self) -> str:
        self.skip_space()
        return self.text[self.position] if self.position < len(self.text) else ""

    def expect(self, character: str) -> None:
        if self.peek() != character:
            raise self.error(f"expected {character!r}")
        self.position += 1

    def alternative(self) -> TypeExpr:
        members = [self.conjunction()]
        while self.peek() == "|":
            self.position += 1
            members.append(self.conjunction())
        return union(*members)

    def conjunction(self) -> TypeExpr:
        members = [self.postfix()]
        while self.peek() == "&":
            self.position += 1
            members.append(self.postfix())
        return intersection(*members)

    def postfix(self) -> TypeExpr:
        expr = self.atom()
        while self.peek() == "*":
            self.position += 1
            expr = star(expr)
        return expr

    def atom(self) -> TypeExpr:
        character = self.peek()
        if character == "(":
            self.position += 1
            expr = self.alternative()
            self.expect(")")
            return expr
        if character == "{":
            self.position += 1
            items = [self.alternative()]
            while self.peek() == ",":
                self.position += 1
                items.append(self.alternative())
            self.expect("}")
            return exactly(*items)
        match = _NAME.match(self.text, self.position)
        if match is None:
            raise self.error("expected a type")
        name = match.group(0)
        self.position = match.end()
        if self.position < len(self.text) and self.text[self.position] == ":":
            self.position += 1
            return self.domain_atom(name)
        if name == ANY_TYPE:
            return ANY
        if name == NOTHING_TYPE:
            return NOTHING
        return Named(name)

    def domain_atom(self, domain: str) -> TypeExpr:
        start = self.position
        depth = 0
        in_string = False
        while self.position < len(self.text):
            character = self.text[self.position]
            if in_string:
                if character == "\\":
                    self.position += 1
                elif character == '"':
                    in_string = False
            elif character == '"':
                in_string = True
            elif character in _OPENERS:
                depth += 1
            elif character in _CLOSERS:
                if depth == 0:
                    break
                depth -= 1
            elif depth == 0 and (character.isspace() or character in _STOPS):
                break
            self.position += 1
        if in_string or depth:
            raise self.error(f"unbalanced brackets or quotes in {domain!r} value")
        text = self.text[start : self.position]
        if not text:
            raise self.error(f"empty {domain!r} value")
        if text.startswith("@"):
            path, separator, fragment = text[1:].partition("#")
            if not separator or not path:
                raise self.error("a type reference needs `@<path>#<fragment>`")
            return DomainRef(domain, path, fragment, self.owner)
        return DomainValue(domain, text)
