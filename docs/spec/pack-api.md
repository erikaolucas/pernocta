# The pack API, version 0.1.0

> **Status: draft (2026-10-20, reviewed against ADRs 0015 to 0017 on 2026-10-22; reading code, §8, and bindings, §9, added 2026-10-27 with [ADR 0020](../decisions/0020-reading-code.md)).** How a pack's code plugs its domains into pernocta. The
> decisions are [ADR 0014](../decisions/0014-packs.md) §4 and §7; the pack format is
> [record-format.md §9](record-format.md#9-packs). The test pack
> [`tests/packs/testkit/0.1.0/`](../../tests/packs/testkit/0.1.0/) is a complete example.

Most of a pack is data. Code is needed only where data can't say enough: deciding whether
one set of values lies inside another, ordering versions, reading a type-source file. A
pack's `domains.toml` declares each domain and its capabilities (record-format §3.10); its
code implements them.

Kinds, templates and types are data only. What their names mean as sets is the core's
business: kinds are closed-world sets of names in one hierarchy
([ADR 0015](../decisions/0015-kinds-graphs-invariants.md) §2), and templates are
structure that other structure follows
([ADR 0017](../decisions/0017-templates.md)). So no pack code implements a kind or a
template. Their values do use pack code: types through domains (§5), and versions,
including a template's own `version`, through version schemes (§6).

## 1. Where the code lives

```toml
# pack.toml
[code]
entry = "testkit_code:register"   # <module>:<function>, inside code/
api = "0.1.0"                     # the version of this API the code is written against
```

- The code is the pack's `code/` directory. It is loaded as a package of its own, with a
  name pernocta chooses, so **a pack's modules import each other relatively**
  (`from . import ranges`).
- The entry function is called once, with a `Registrar`.
- pernocta writes no byte-code caches into pack directories.
- A pack that has code but whose `api` isn't this pernocta's, exactly, is not loaded (K12).
  The version is semver ([ADR 0035](../decisions/0035-versions.md)): until compatibility
  between versions is decided, every change to this API raises its minor version.

## 2. Imports

Pack code may import:
- `pernocta.packapi`, and nothing else from pernocta
- the pack's own modules, relatively
- the standard library, except these modules: `asyncio`, `concurrent`, `ctypes`, `ftplib`,
  `http`, `imaplib`, `importlib`, `multiprocessing`, `poplib`, `smtplib`, `socket`,
  `socketserver`, `ssl`, `subprocess`, `telnetlib`, `urllib`, `webbrowser`, `xmlrpc`

pernocta checks every `.py` file under `code/` before importing any of it, by reading its
import statements. A file that breaks the rule, or isn't valid Python, stops the pack's
code from loading (K12).

This is a policy, not a sandbox: Python can't be sandboxed, and installing a pack with code
is a decision to trust it. The policy keeps packs deterministic (P7: no network, no other
processes), away from pernocta's internals, which change without notice, and free of
dependencies that pernocta can't yet install. Dependency handling for pack code is
deferred (ADR 0014).

## 3. `pernocta.packapi`

| Name | What it is |
|---|---|
| `Registrar` | What the entry function receives (§4) |
| `Domain` | The interface a set domain implements (§5) |
| `KeyScheme` | The interface a version scheme implements (§6) |
| `Answer` | `YES`, `NO` or `UNKNOWN`; `Answer.of(bool)` |
| `RangeDomain` | The core's generic domain of version ranges, over a `KeyScheme` |
| `FinitePoset` | The core's generic domain of names ordered by `refines` |
| `Grammar`, `SyntaxTree`, `SyntaxNode`, `Query`, `Match` | Reading code with Tree-sitter (§8) |
| `Position`, `Range` | Places in a file: lines and columns from 1, columns in code points (§8) |
| `BindingScheme`, `SourceFile`, `Definition`, `Partial`, `DefinitionIndex`, `Resolution` | The binding capability (§9) |
| `EdgeScheme`, `Import` | The edges capability (§10) |
| `API_VERSION` | `"0.1.0"` |

## 4. The registrar

```python
from pernocta.packapi import Registrar

def register(pack: Registrar) -> None:
    pack.set_domain("testkit.int", IntRanges())        # capability `set`
    pack.version_scheme("testkit.version", Dotted())   # capability `version_scheme`
    pack.set_domain("testkit.schema", Schemas())       # `set`, and `type_source` (§5)
```

| Method | Registers | Provides |
|---|---|---|
| `set_domain(name, domain)` | a `Domain` whose `id` is `name` | `set`; and `type_source` if the domain overrides `resolve` |
| `version_scheme(name, scheme)` | a `KeyScheme` | `version_scheme`, and with it `set`: the core builds a `RangeDomain` over the scheme |
| `grammar(name)` | nothing: returns a `Grammar` (§8) | reading files with a grammar one of the pack's domains declares |
| `binding(name, scheme)` | a `BindingScheme` whose `id` is `name` (§9) | `binding` |
| `edges(name, scheme)` | an `EdgeScheme` whose `id` is `name` (§10) | `edges` |

- **Only what `domains.toml` declares.** Registering a name the pack doesn't declare, a
  capability its domain doesn't declare, the same name twice, the wrong kind of object, or
  a domain whose `id` differs from its name is refused (K12), one registration at a time;
  the rest are kept.
- **A declared capability nothing implements** leaves its values *unknown* (K11, info).
- **`binding`** is registered with `binding(name, scheme)` (§9). A domain declared with
  it is also what an element's `language` names (record-format §3.1).

## 5. Domains

A `Domain[T]` is a family of sets over values of type `T`, with lattice operations
(partial-knowledge.md §3). Values must be immutable and hashable, and equal values must
compare equal.

| Method | Contract |
|---|---|
| `top()`, `bottom()` | Everything, and nothing |
| `meet(a, b)`, `join(a, b)` | Intersection and union |
| `leq(a, b)` | Whether `a ⊆ b`: `YES`, `NO`, or `UNKNOWN` when the domain can't decide. Never a wrong answer |
| `is_empty(a)` | Whether `a` has no members, three-valued likewise |
| `parse(text)` | The value written `text` after `<domain>:`. Raises `ValueError` for text that isn't one |
| `render(value)` | The canonical text: `parse(render(v)) == v` |
| `witness(a, b)` | Optional: a member of `a` outside `b`, rendered, for explanations |
| `atoms(value)` | Optional: single-member values whose union is `value`, if the domain can list them |
| `implements(value, name)` | Optional: whether every member belongs to the abstract type `name` (for example, every JSON value is a `messaging.request`). The default is `NO` |
| `resolve(root, path, fragment)` | For `type_source`: the value that `<domain>:@<path>#<fragment>` names. `path` is relative to `root`, the directory of the project or pack whose file holds the reference; pernocta has already checked that it stays inside `root`. Raises `ValueError`, `LookupError` or `OSError` if the definition can't be read |

- **Text** is delimited by the type language: inside a type expression, a value ends at
  whitespace, `|`, `&` or `,`, except inside balanced brackets or quotes
  (`testkit.schema:[id,value]`).
- **Determinism.** Answers depend only on the arguments and, for `resolve`, the file read.
- **Failures never stop a check.** Any other exception from a domain, or a method that
  returns something other than an `Answer` where one is due, makes the answer that
  depended on it *unknown*, with the reason (`pack testkit raised RuntimeError in
  testkit.int.leq: …`).

## 6. Version schemes

A `KeyScheme[K]` reads and writes one kind of version. Keys must be hashable and totally
ordered.

| Method | Contract |
|---|---|
| `parse_key(text)` | The key for a version. Raises `ValueError` for text that isn't one |
| `render_key(key)` | The canonical text: `parse_key(render_key(k)) == k` |

The core supplies the ranges and their set algebra (`RangeDomain`): `>=2.0 <3.0`, `==3.13`,
`!=1.0`, `||`, `*` and `nothing`. A version value `<scheme>:<range>`, such as
`testkit.version:>=1`, is decided through the scheme it names.

## 7. Testing a pack

`pernocta.packapi.testing` checks a pack the way pernocta will use it. Pack tests live
outside `code/`, since they import a test framework that pack code may not.

```python
from pathlib import Path
from pernocta.packapi.testing import check_domain, check_key_scheme, check_pack

PACK = Path(__file__).parents[1]

def test_the_pack_loads():
    check_pack(PACK)            # strict=True also fails on unimplemented capabilities

def test_int_ranges_are_a_lattice():
    ints = IntRanges()
    check_domain(ints, [ints.parse(t) for t in ("0..9", "5..20", "7", "..3", "10..")])

def test_versions():
    check_key_scheme(Dotted(), ["1", "1.2", "1.10", "2"])
```

| Function | Checks |
|---|---|
| `check_pack(root, strict=False)` | The pack loads, its code loads and registers cleanly; with `strict`, every declared capability is implemented |
| `check_domain(domain, values)` | On every pair and triple of the values, plus `top` and `bottom`: the round trip of `parse` and `render`; idempotence, commutativity, associativity and absorption of `meet` and `join`; `top` and `bottom` as identities; `leq` agreeing with `meet` wherever it isn't `UNKNOWN`, and transitive; `is_empty` agreeing with `bottom`; atoms joining back to their value; witnesses never contradicting `leq` |
| `check_key_scheme(scheme, texts)` | Round trips, and a total order on the keys |

Each `check_*` raises `AssertionError` listing every problem; `pack_problems`,
`domain_problems` and `key_scheme_problems` return the lists instead. A few well-chosen
values go a long way: nested, overlapping, disjoint, single members, unbounded. Values drawn
by a property-testing library such as Hypothesis work too.

## 8. Reading code

The core holds the Tree-sitter machinery and its grammars; a pack says what the code means
([ADR 0020](../decisions/0020-reading-code.md) §1). A domain declares the grammars its code
reads files with (`grammars = ["python"]` in `domains.toml`, record-format §3.10; the
TypeScript pack declares `typescript` and `tsx`), and the
entry function asks the registrar for it:

```python
from pernocta.packapi import Registrar

DEFINITIONS = "(function_definition name: (identifier) @name) @definition"

def register(pack: Registrar) -> None:
    python = pack.grammar("python")
    pack.set_domain("example.names", Names(python, python.query(DEFINITIONS)))
```

- **Ask in the entry function.** `grammar(name)` for a grammar no domain declares is
  refused (K12), like a registration `domains.toml` doesn't declare, and the `Grammar` it
  returns can't be used.
- **A grammar is loaded when first used,** and only from what `pernocta pack fetch`
  fetched: a check never downloads. While a grammar isn't fetched, every method that needs
  it raises `LookupError`, which makes the answer that depended on it *unknown* (§5), and
  the project shows K15. Compile queries lazily, or catch `LookupError` in the entry
  function, so that a grammar not yet fetched doesn't stop the code from registering.
- **Queries** are Tree-sitter queries, in `.scm` syntax; a pack keeps them in its own
  files and reads them relative to its code, or writes them inline.

| Name | What it is |
|---|---|
| `Grammar.parse(source)` | The `SyntaxTree` of `source`: `bytes` (UTF-8) or `str` |
| `Grammar.query(text)` | A compiled `Query`. Raises `ValueError` if it isn't a valid query for the grammar |
| `Grammar.available` | Whether the grammar can be loaded now |
| `SyntaxTree.root` | The root `SyntaxNode` |
| `SyntaxNode` | `type`, `is_named`, `has_error` (a syntax error or missing token inside it), `text`, `range`, `byte_range`, `parent`, `children`, `named_children`, `field(name)`, `fields(name)`. Equal when it is the same node of the same tree |
| `Query.captures(node)` | `(capture name, node)` pairs inside `node`, in document order |
| `Query.matches(node)` | `Match`es inside `node`, in document order: `pattern` (the pattern's index) and `captures` (name → nodes) |
| `Position`, `Range` | `Position(line, column)`, both from 1, the column in Unicode code points; `Range(start, end)`, `end` just after the last character, with `contains(other)`. As the API gives code locations (api.md §4.3) |

## 9. Bindings

A domain with the `binding` capability names code in elements' `binds`
(`python:quakelog.store:EventStore`, record-format §2.5). Its pack registers a
`BindingScheme` for it ([ADR 0020](../decisions/0020-reading-code.md) §2):

```python
from pernocta.packapi import BindingScheme, Registrar

def register(pack: Registrar) -> None:
    pack.binding("python", PythonBindings(pack.grammar("python")))
```

The core reads every file the project's `[pack.<id>] include` names (record-format §8),
asks the scheme for each file's definitions, and builds an index of them. It then asks the
scheme what each binding names and which definitions lie inside which, to find bindings
that name nothing (D1), code no binding covers (D4), and code two elements tie for (D8).

| Method | Contract |
|---|---|
| `definitions(file)` | Required. The `Definition`s in one `SourceFile` (`path`, relative to the project root; `source`, bytes; `settings`, the project's `[pack.<id>]` table). Return `Partial(definitions, reason)` for a file the scheme couldn't read completely, such as one with syntax errors: what is missing from it is *unknown*. Raise `LookupError` if it can't be read at all |
| `resolve(symbol, index)` | The `Resolution` of a binding's symbol (the text after `<domain>:`): `YES` with the definitions it names, `NO`, or `UNKNOWN` with a reason. The default takes the definitions with exactly that symbol, and answers `UNKNOWN` rather than `NO` while any file is incomplete. Override it where the language narrows the answer: the Python pack looks only at the module the symbol names |
| `contains(outer, inner)` | Whether one definition lies inside another, as an `Answer`. The default compares their ranges within one file |
| `settings_problems(settings)` | What is wrong with the `[pack.<id>]` table, each finding K16. The core checks `include` itself |

- **`Definition`**: `symbol` (the canonical text, as a binding writes it), `kind` (the
  scheme's own word: `module`, `class`, `function`, …), `file` (the `SourceFile`'s
  `path`), `range` and `name_range` (§8), and `parent`, the symbol of the definition it
  lies in, or `None` at a file's top. Definitions whose parent is a file's top are what D4
  lists.
- **`DefinitionIndex`**: `definitions` (by file), `incomplete` (file → reason), and
  `by_symbol(symbol)`.
- **Deterministic and syntactic.** A file's definitions depend only on the file and the
  settings. Names a module only imports, generated code and other semantics wait for SCIP
  (ADR 0004): answer `UNKNOWN` where syntax can't tell.
- **Failures never stop a check:** an exception from a scheme makes what depended on it
  *unknown*, as for domains (§5).
- Rename suggestions (ADR 0004) come later.

## 10. Edges

A domain with the `edges` capability, and `binding` with it, lists the imports in each file
its project includes ([ADR 0030](../decisions/0030-two-languages-import-edges-ci-gate.md)
§2). Its pack registers an `EdgeScheme` for it:

```python
from pernocta.packapi import Registrar

def register(pack: Registrar) -> None:
    python = pack.grammar("python")
    pack.binding("python", PythonBindings(python))
    pack.edges("python", PythonImports(python))
```

The core reads each file once, asks the binding scheme for its definitions and the edge
scheme for its imports, and keeps both in the code index. An import's target is the first
of its `targets` that the binding scheme resolves in the project; none is something outside
it, a library or a runtime's module.

| Method | Contract |
|---|---|
| `imports(file)` | Required. The `Import`s in one `SourceFile`, in the order they are written. Raise `LookupError` if the file can't be read at all: its imports are *unknown*. A file with syntax errors gives the imports that could be read |

- **`Import`**: `source`, the symbol of the module or definition the import is written in,
  as a binding writes it (`app.store:Store.load`, `src/core/scene#Scene.load`); `targets`,
  the symbols it may name, most specific first (`app.store:Store`, `app.store.Store`,
  `app.store`), empty when nothing in the project could be meant; `specifier`, as written
  (`app.store`, `../core`, `react`); `range`, where the import is (§8); and `phase`: `load`
  when the module loads, `run` later (inside a function, or a dynamic import), `build` for
  types only.
- **Targets are guesses syntax can make,** not answers: the scheme lists what a name could
  be, and the project's definitions decide. A name a module only re-exports is listed with
  the module as a later target, so the import still lands on the module.
- **Deterministic and syntactic,** as definitions are (§9): a file's imports depend only on
  the file and the settings. Calls and references wait for SCIP (ADR 0020).
- **Failures never stop a check:** an exception from a scheme makes the file's imports
  *unknown*, as for domains (§5).
