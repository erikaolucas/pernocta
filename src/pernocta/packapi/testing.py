"""Checks for pack authors: a pack loads, and its domains obey the laws pernocta relies on.

    from pernocta.packapi.testing import check_domain, check_key_scheme, check_pack

    def test_the_pack_loads():
        check_pack(Path(__file__).parents[1])  # the pack's directory

    def test_sizes_are_a_lattice():
        sizes = Sizes()
        check_domain(sizes, [sizes.parse(t) for t in ("0..3", "2..9", "7", "*", "nothing")])

Each `check_*` raises AssertionError listing every problem; each `*_problems` returns the
list. Laws are checked on every pair and triple of the sample values, plus `top` and
`bottom`, so a few well-chosen values go a long way: overlapping, disjoint, nested, single
members. Values drawn by a property-testing library such as Hypothesis work too.

Answers may be unknown wherever a domain can't decide; the laws only forbid answers that
are wrong. Pack tests live outside the pack's `code/` directory, since they import a test
framework that pack code may not.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Sequence
from functools import reduce
from pathlib import Path
from typing import Any

from pernocta.registry.code import load_code
from pernocta.sets.domain import Domain
from pernocta.sets.logic import Answer
from pernocta.sets.ranges import KeyScheme
from pernocta.store.packs import load_pack
from pernocta.store.problems import LoadError, Severity

MAX_VALUES = 12  # triples of at most this many values, plus top and bottom


type _Law = tuple[str, Callable[..., bool]]
type _Unary = tuple[str, Callable[[Domain[Any], Any], bool]]
type _Binary = tuple[str, Callable[[Domain[Any], Any, Any], bool]]
type _Ternary = tuple[str, Callable[[Domain[Any], Any, Any, Any], bool]]


def _empty_agrees(d: Domain[Any], a: Any) -> bool:
    answer = d.is_empty(a)
    return answer is Answer.UNKNOWN or (answer is Answer.YES) == (a == d.bottom())


def _leq_agrees(d: Domain[Any], a: Any, b: Any) -> bool:
    answer = d.leq(a, b)
    return answer is Answer.UNKNOWN or (answer is Answer.YES) == (d.meet(a, b) == a)


def _transitive(d: Domain[Any], a: Any, b: Any, c: Any) -> bool:
    chained = d.leq(a, b) is Answer.YES and d.leq(b, c) is Answer.YES
    return not chained or d.leq(a, c) is not Answer.NO


# Each law names its values {a}, {b}, {c}; each check takes the domain and those values.
UNARY: tuple[_Unary, ...] = (
    ("parse(render({a})) gives the value back", lambda d, a: d.parse(d.render(a)) == a),
    ("meet({a}, {a}) is {a}", lambda d, a: d.meet(a, a) == a),
    ("join({a}, {a}) is {a}", lambda d, a: d.join(a, a) == a),
    ("meet({a}, top) is {a}", lambda d, a: d.meet(a, d.top()) == a),
    ("join({a}, bottom) is {a}", lambda d, a: d.join(a, d.bottom()) == a),
    ("meet({a}, bottom) is bottom", lambda d, a: d.meet(a, d.bottom()) == d.bottom()),
    ("join({a}, top) is top", lambda d, a: d.join(a, d.top()) == d.top()),
    ("{a} ⊑ {a} isn't no", lambda d, a: d.leq(a, a) is not Answer.NO),
    ("bottom ⊑ {a} isn't no", lambda d, a: d.leq(d.bottom(), a) is not Answer.NO),
    ("{a} ⊑ top isn't no", lambda d, a: d.leq(a, d.top()) is not Answer.NO),
    ("is_empty({a}) agrees with whether it is bottom", _empty_agrees),
    ("the atoms of {a} are non-empty and join back to it", lambda d, a: _atoms_join(d, a)),
)
BINARY: tuple[_Binary, ...] = (
    ("meet({a}, {b}) is commutative", lambda d, a, b: d.meet(a, b) == d.meet(b, a)),
    ("join({a}, {b}) is commutative", lambda d, a, b: d.join(a, b) == d.join(b, a)),
    ("meet({a}, join({a}, {b})) is {a}", lambda d, a, b: d.meet(a, d.join(a, b)) == a),
    ("join({a}, meet({a}, {b})) is {a}", lambda d, a, b: d.join(a, d.meet(a, b)) == a),
    ("{a} ⊑ {b} agrees with meet({a}, {b}) being {a}", _leq_agrees),
    (
        "a witness of {a} outside {b} means {a} ⊑ {b} isn't yes",
        lambda d, a, b: d.witness(a, b) is None or d.leq(a, b) is not Answer.YES,
    ),
)
TERNARY: tuple[_Ternary, ...] = (
    (
        "meet is associative on {a}, {b}, {c}",
        lambda d, a, b, c: d.meet(a, d.meet(b, c)) == d.meet(d.meet(a, b), c),
    ),
    (
        "join is associative on {a}, {b}, {c}",
        lambda d, a, b, c: d.join(a, d.join(b, c)) == d.join(d.join(a, b), c),
    ),
    ("⊑ is transitive through {a}, {b}, {c}", _transitive),
)


def _show(domain: Domain[Any], value: Any) -> str:
    try:
        return domain.render(value)
    except Exception:
        return repr(value)


def domain_problems[T](domain: Domain[T], values: Sequence[T]) -> list[str]:
    """Where `domain` breaks the lattice laws, on these sample values."""
    try:
        extremes = [domain.top(), domain.bottom()]
    except Exception as error:
        return [f"top() or bottom() raised {type(error).__name__}: {error}"]
    samples: list[T] = []
    for value in [*values[:MAX_VALUES], *extremes]:
        if value not in samples:
            samples.append(value)
    problems: list[str] = []
    tables: tuple[tuple[Sequence[_Law], int], ...] = ((UNARY, 1), (BINARY, 2), (TERNARY, 3))
    for laws, arity in tables:
        for chosen in itertools.permutations(samples, arity):
            names = dict(zip("abc", (_show(domain, v) for v in chosen), strict=False))
            for template, check in laws:
                law = template.format(**names)
                try:
                    if not check(domain, *chosen):
                        problems.append(law)
                except Exception as error:
                    problems.append(f"{law}: raised {type(error).__name__}: {error}")
    return list(dict.fromkeys(problems))


def _atoms_join[T](domain: Domain[T], value: T) -> bool:
    atoms = domain.atoms(value)
    if atoms is None:
        return True
    if any(domain.is_empty(atom) is Answer.YES for atom in atoms):
        return False
    return reduce(domain.join, atoms, domain.bottom()) == value


def check_domain[T](domain: Domain[T], values: Sequence[T]) -> None:
    _raise(f"domain {domain.id!r}", domain_problems(domain, values))


def key_scheme_problems[K](scheme: KeyScheme[Any], texts: Sequence[str]) -> list[str]:
    """Where a version scheme fails: round trips, and a total order on these versions."""
    problems: list[str] = []
    keys: list[Any] = []
    for text in texts:
        try:
            key = scheme.parse_key(text)
            if scheme.parse_key(scheme.render_key(key)) != key:
                problems.append(f"parse_key(render_key({text!r})) doesn't give the key back")
            keys.append(key)
        except Exception as error:
            problems.append(f"{text!r}: raised {type(error).__name__}: {error}")
    for a, b in itertools.combinations(keys, 2):
        try:
            if [a < b, b < a, a == b].count(True) != 1:
                problems.append(f"keys {a!r} and {b!r} aren't totally ordered")
        except Exception as error:
            problems.append(f"comparing {a!r} and {b!r} raised {type(error).__name__}: {error}")
    return problems


def check_key_scheme(scheme: KeyScheme[Any], texts: Sequence[str]) -> None:
    _raise("version scheme", key_scheme_problems(scheme, texts))


def pack_problems(root: Path, strict: bool = False) -> list[str]:
    """What stops the pack in `root` from loading or its code from working.

    Warnings and errors count; with `strict`, so do info findings, such as a declared
    capability without an implementation.
    """
    try:
        pack = load_pack(root)
    except LoadError as error:
        return [str(problem) for problem in error.problems]
    findings = [*pack.findings, *load_code(pack.pack).findings]
    return [str(f) for f in findings if strict or f.severity is not Severity.INFO]


def check_pack(root: Path, strict: bool = False) -> None:
    _raise(f"pack in {root}", pack_problems(root, strict))


def _raise(what: str, problems: list[str]) -> None:
    if problems:
        raise AssertionError(f"{what}:\n" + "\n".join(f"- {p}" for p in problems))
