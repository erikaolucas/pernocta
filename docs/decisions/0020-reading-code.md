# ADR 0020: The core reads code with Tree-sitter and SCIP; packs give it meaning

**Status:** accepted (2026-10-27, project owner). §1 says how grammars are fetched, after
checking the package (2026-10-27): since its version 1.0 it downloads grammars on demand
rather than bundling them.
Amended by [ADR 0030](0030-two-languages-import-edges-ci-gate.md): D2 and D3 arrive on Tree-sitter import edges, through the `edges` pack capability, before SCIP (§5).
Amended by [ADR 0038](0038-init-as-pattern-matching.md) (2026-12-04): calls and data flow are read from syntax too, through the same capability, without waiting for SCIP (§5).
**Amends:**
- FOUNDING **P10**: the core may carry language-neutral parsing machinery and grammars,
  which it applies only as packs direct (§1)
- [ADR 0004](0004-bindings.md): the core, not each language pack, holds Tree-sitter and
  SCIP support ("the core needs no SCIP code" no longer holds)
- [ADR 0014](0014-packs.md) §7: pack code reaches Tree-sitter and SCIP through
  `pernocta.packapi`; dependencies of pack code stay deferred

## Context

Bindings (ADR 0004) name code symbolically, as `<language>:<canonical name>`, and only a
language pack can interpret them. To find, validate and check bindings, a pack must read
code. Tree-sitter (syntax, fast, many languages) and SCIP (semantics: symbols, references,
across files) are the established tools (P4), and reading code mustn't favour one language
over another: Python's own `ast` module would.

Pack code may import only `pernocta.packapi`, its own modules and the standard library
(ADR 0014 §7), and dependency handling for packs was deferred. Tree-sitter needs a
runtime and a grammar per language; SCIP needs an indexer, run as a separate program, and
a reader for its output.

## Decision

### 1. The core holds the machinery; packs hold the meaning

- **The core depends on Tree-sitter's Python bindings and on one package that provides the
  grammars of many languages** (`tree-sitter-language-pack`, 372 languages, MIT). No
  language is favoured: each is a grammar from the same source, chosen by name. If its
  costs prove prohibitive, allowed dependencies declared by packs take its place (ADR
  0014's deferred dependency handling).
- **Grammars are fetched explicitly, never during a check.** Since its version 1.0 the
  package downloads a language's grammar on first use, verified by checksum, into a cache.
  Checks must run offline and deterministically (P7), so pernocta fetches grammars only as
  a separate step, as packs are installed: the grammars its language packs name, into
  pernocta's own cache directory. A check never downloads: a grammar that isn't there
  makes what depends on it unknown (P14), with a finding that says how to fetch it. Each
  grammar's version and checksum come from the pinned package version. The last version
  that bundled grammars (0.13.0, about 20 MB, no longer updated) is the fallback if this
  proves unworkable.
- **The core reads SCIP indexes** (`index.scip`) and runs indexers as separate programs,
  at pinned versions. This comes with the code index (slice 3); until then bindings are
  checked with Tree-sitter alone, as ADR 0004 already allows.
- **Pack code reaches both through `pernocta.packapi`:** parse a file with a named
  grammar, run a Tree-sitter query, and (later) read the symbols of a SCIP index.
- **A language pack supplies what the code means:** which grammar its files use and which
  files are its (`[pack.<id>] include`), its Tree-sitter queries (`.scm` files in the
  pack), its canonical symbol names, and later how they map to SCIP symbols and which
  indexer to run.
- **P10 is reworded:** "The core has no built-in knowledge of any programming language,
  data format, protocol, type-source format or version scheme. It may carry
  language-neutral parsing machinery and third-party grammars, which it applies only as a
  pack directs: a language with no pack is not read at all."

### 2. Language packs implement the binding capability

A domain with the `binding` capability (record-format §3.10) implements, in pack code
(pack-api.md):

| Operation | Answers |
|---|---|
| `definitions(file)` | The definitions in a file: canonical name, kind (module, class, function, …), range, name range, and enclosing definition |
| `resolve(symbol)` | The definitions a canonical name names: yes (with them), no, or unknown (ADR 0004's partial knowledge) |
| `contains(a, b)` | Whether definition b lies inside a: three-valued |

Rename suggestions, also listed in ADR 0004, wait.

### 3. Bindings in the model don't change

A binding stays the string ADR 0004 defines, in an element's `binds` list. Model files
never hold ranges, line numbers or content hashes: those change with every edit to the
code, and would make the model costly to keep current (P12). Everything about where code
is, is derived from the code on each check, and cached once the working store exists.

### 4. Both directions

- **From code to the model:** list definitions, choose one, and bind it to a new or an
  existing element. Writing the binding checks that it resolves. Code no element covers
  (D4) is the list to work from.
- **From the model to code:** an element exists before its code. Its binding is written
  after the code, or ahead of it, naming the symbol the code will have. A binding ahead of
  its code is expected while the element is before `implementation` (ADR 0019).

### 5. Findings

| Code | Finding | Severity |
|---|---|---|
| D1 | A binding that resolves to nothing | by `lifecycle_status` (ADR 0019): error from `implementation` to `deprecated`; info before `implementation` and when `decommissioned`; warning when not stated. A pack that can't tell (unknown) makes it a warning |
| D4 | Code that no binding covers: a file the language pack's `include` takes, with definitions no element binds | info, one per file |
| D8 | An ambiguous binding: two elements' bindings tie for the same code (ADR 0004's resolution, rule 4) | warning |

Edges between definitions (imports, calls), undeclared dependencies (D2) and unsupported
connections (D3) come with SCIP and the code index.

*Added on implementation (2026-10-27, project owner):* a binding that **nothing can
check** is an error, **D9**, once per binding: its domain's pack has no working binding
implementation (no code, code that failed to load), or its grammar can't be loaded, since a
grammar not fetched is a pack that can't do its work. "A pack that can't tell" above stays
as it was: a working pack that can't decide one binding, for example because a file has
syntax errors, gives at most a warning. So a check in CI needs `pernocta pack fetch` first,
as it needs the packs installed.

### 6. Code locations in results

The API gives code as locations (api.md §4.3): a file, a `file://` URI, the definition's
range, and its name's range, as language servers tell them apart (an editor jumps to the
name; a view highlights the whole). Lines start at 1, as `file:line` and SARIF count them;
columns count Unicode code points, which language servers can be asked for (protocol
3.17). Frontends that need UTF-16 columns convert.

### 7. Language servers

- **Not a source of symbols for the core.** A SCIP index is a batch snapshot of what a
  language server knows: deterministic and cacheable, as P7 and CI need. A language
  server is a running, stateful process per language whose answers depend on timing.
- **Later, a frontend.** A pernocta language server over the API could show findings as
  diagnostics, an element and its requirements on hover, and "bound to …" above code, in
  any editor; the VS Code extension (phase 4) can build on it. Locations are already in
  its shape.

## Consequences

- **Dependencies:** Tree-sitter's Python bindings and `tree-sitter-language-pack`.
  Checked 2026-10-27: actively maintained (85 releases, 1.22.1 on 2026-10-12), MIT, its
  bundled native components all permissively licensed; grammars fetched on demand (§1),
  each under its own grammar's licence. Later, SCIP's protobuf definitions.
- **Confirmed while implementing (2026-10-27):**
  - *Pinning.* A package version names one GitHub release. Its manifest pins one bundle
    per platform (all 372 grammars, about 23 MB) by SHA-256, which the package checks on
    download. Grammars have no versions or checksums of their own: pinning the package
    exactly pins them all. pernocta pins `tree-sitter-language-pack==1.22.1`.
  - *Implicit downloads.* `get_language` downloads the bundle if it isn't cached. Once it
    is, every grammar loads from the cache, offline. So pernocta loads a grammar only if
    `downloaded_languages()` (a listing of its cache directory) has it, and calls
    `download` only in `pernocta pack fetch`. The cache is pernocta's own
    (`PERNOCTA_GRAMMARS_DIR`, or the user's cache directory).
  - *Grammars are declared in data:* a domain's `grammar` field (record-format §3.10), so
    the grammars a project needs follow from its packs, and K15 reports one that can't be
    loaded.
- **A command fetches grammars** (for example `pernocta pack fetch`, beside `pack lock`),
  and a finding reports a grammar a language pack needs that isn't fetched.
- **pack-api.md:** the Tree-sitter access and the binding operations (§2), under the same
  pack API version until the first release.
- **record-format revision 10:** D1, D4 and D8 in §6; `[pack.<id>] include` for language
  packs (§8).
- **api.md:** code locations gain ranges, replacing `lines`.
- **FOUNDING P10** is reworded as §1 says.
- **Deferred:** rename suggestions, SCIP, D2 and D3, and allowed dependencies for packs.
