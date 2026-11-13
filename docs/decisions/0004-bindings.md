# ADR 0004: Bindings: how elements name code

**Status:** accepted (2026-10-13, project owner). Amended by
[ADR 0013](0013-ports-parents-isolation.md): only leaf elements bind to code. Amended by
[ADR 0014](0014-packs.md): a binding scheme is a pack's domain that declares the `binding`
capability. Amended by [ADR 0020](0020-reading-code.md): the core holds Tree-sitter and SCIP
support, which language packs use; the binding operations are listed there (§2).
Amended by [ADR 0030](0030-two-languages-import-edges-ci-gate.md): the TypeScript binding form `typescript:<module path>[#<export>[.<member>]]`.

## Context

An element is bound to the code that implements it:
- a code object: a class, function, method, namespace or module, variable or constant
- or a whole file or directory

Bindings must survive edits that move lines, and should survive refactors. The core knows
no programming language ([ADR 0009](0009-core-is-format-agnostic.md)), so it can't
interpret symbol names itself.

The scip-clang run on mtbf showed three things:
- SCIP symbol strings are language-specific.
- C++ function symbols carry a signature hash that changes whenever a signature changes.
- X-macro declarations resolve to references on the `.def` lines.

Importing existing codebases is deprioritised (structure-format D-10), so for now
bindings are created by a person or agent **selecting** a definition, not by bulk
extraction.

## Decision

### Binding forms

A binding is a string `<scheme>:<value>`:

| Scheme | Value | Example | Provided by |
|---|---|---|---|
| `path` | A path glob relative to the project root | `path:src/quakelog/schema.sql`, `path:src/quakelog/**` | the core (paths aren't a language) |
| a language plugin's ID | A symbol name in that plugin's canonical form | `python:quakelog.store:EventStore`, `python:quakelog.sync:run_fetch`, `cxx:engine::state::Store` | the language plugin |

- **The core treats the symbol value as opaque.** Only the plugin parses, normalises and
  resolves it.
- **Each plugin documents its canonical form.** For Python it is `module:qualname`, the
  form the standard library's `pkgutil.resolve_name` uses. For C++ it is the qualified
  name *without* a signature hash; a signature suffix is added only to tell overloads
  apart.
- **An element may have several bindings.** They are stored sorted.

### Creating a binding (MVP)

The user or agent selects a definition, for example a token in the editor, an entry in a
list, or a file. The language plugin turns the selection into the canonical symbol
string. To do that, plugins provide **definition listing**: the definitions in a file,
with their kinds and canonical names. Tree-sitter, syntax only, is enough for this.
**SCIP is not needed in the MVP.**

| Capability | Needs | When |
|---|---|---|
| List the definitions in a file; build canonical names; check a bound definition still exists (D1) | Syntax: Tree-sitter, in the language plugin | MVP |
| Module-level dependencies from imports (the dependency graph, D2) | Syntax: import statements | MVP, where the language allows it |
| References and call edges; resolving a name across files (aliases, re-exports, overloads); tracking renames and moves; importing an existing codebase | Semantics: SCIP, or a language server | Later |

### Resolution

Each piece of code is owned by at most one element:

1. **A symbol binding beats a path binding.**
2. **Among symbol bindings, the innermost definition wins.** A method binding beats its
   class binding. The plugin answers "is A inside B?".
3. **Among path bindings, the more specific glob wins:** a longer literal prefix first,
   then fewer wildcards.
4. **On a tie,** the result is reported as an **ambiguous binding** finding, never
   resolved silently (P2). (Ties between an ancestor and a descendant can no longer occur:
   since ADR 0013, only leaves bind.)

### Partial knowledge (P14)

A plugin answers "does this symbol exist?" with yes, no or **unknown**. Unknown covers
cases such as definitions created dynamically in Python, or code produced by macros that a
syntax parser can't expand: mtbf's `HOST_FN` X-macro declarations are a real example. An
unknown answer produces a *possible* dangling-binding finding, not an error. Where symbols
can't be resolved syntactically at all, a `path` binding is the honest fallback.

## Consequences

- The binding syntax `symbol:c++ …` used in the mtbf extraction and the spec is
  historical. The new form is `cxx:…`.
- The language-adapter plugin interface (core-architecture.md §4) gains: list
  definitions, canonical-name construction, existence check (three-valued), containment
  ("is A inside B?"), and rename suggestions for dangling bindings.
- The core needs no SCIP code. SCIP support arrives later as a semantic capability of
  language plugins.

## Added on implementation

- **Path globs leave out what git ignores** (2026-11-13, record-format §2.5). pernocta's
  own model found `path:src/pernocta/api/**` binding `__pycache__/*.pyc` files. Git's
  ignore rules, asked of git itself (`git ls-files --others --ignored --exclude-standard
  --directory`), are the first measure: a tracked file always counts, and an ignored
  directory isn't walked. Language packs saying which files are source may follow.
