# ADR 0009: The core is agnostic to languages, data formats and protocols

**Status:** accepted (2026-10-13, project owner). Amended by [ADR 0014](0014-packs.md):
plugins are replaced by packs, data first with optional code; the plugin types below
become pack contents and domain capabilities. Amended by [ADR 0015](0015-kinds-graphs-invariants.md): connection kinds join the
vocabulary packs provide.
**Amends:** FOUNDING **P10** (language-neutral by design), which it strengthens.

## Context

P10 already made element kinds language-neutral, with per-language adapters. The
quakelog project (Python, JSON over HTTP, SQLite) raised the question of where support for
those technologies lives. Building any of them into the core would make the core's
design follow whichever technologies the first projects use.

## Decision

The core has **no built-in knowledge of any programming language, data format, protocol,
contract format or version scheme** of the systems it models. All of these are provided
by **plugins**:

| Plugin type | Provides | Examples |
|---|---|---|
| Language adapter | Code extraction (Tree-sitter grammars, SCIP indexers), symbol and binding resolution, a native type domain | Python, C++, Zig |
| Set domain | ⊤, ⊥, meet, join, three-valued inclusion and emptiness, witnesses (ADR 0008) | JSON payloads, regular languages |
| Protocol provider | Protocol definitions: roles, messages, sequences, stacking | HTTP, gRPC, `call.python`, wasm host imports, I²C |
| Contract format | Parsing a boundary artifact into the canonical protocol model; translators | OpenAPI, protobuf, SQL DDL, X-macro manifests |
| Version scheme | Parsing and ordering versions, so ranges become intervals | SemVer, PEP 440, CalVer |
| Exporter | Rendering the model in another format | LikeC4, Mermaid, SARIF |

The core provides only generic machinery: the model graph, IDs, ports and connections,
generic lattice and interval domains, propagation, graded checks, the index, the plugin
host, and the MCP and CLI surfaces.

**Scope of "agnostic".** This is about the systems being *modelled*. pernocta's own files
(`pernocta.toml`, requirement front matter, its model store) necessarily have a fixed
format. That is internal to pernocta, not a dependency on the modelled system's
technologies.

## Consequences

- P10 is restated (below).
- The first plugins (Python adapter, JSON domain, HTTP and `call.python` protocols, PEP
  440 versions, SQL DDL contracts) ship *beside* the core, built against the same plugin
  API third parties would use. They are not shortcuts inside it.
- The core's tests use a synthetic test plugin, so they prove the core works without any
  real technology plugin installed.

**P10 text, as amended in FOUNDING:**

> **P10. Language-, format- and protocol-agnostic core.** The core has no built-in
> knowledge of any programming language, data format, protocol, contract format or version
> scheme. All of them are plugins: language adapters map code onto language-neutral
> element kinds; protocol and contract plugins describe how elements connect;
> cross-language connections are modelled explicitly through boundary artifacts (API
> schemas, protobuf, SQL schemas, queue topics, FFI declarations), which are first-class
> interface elements.
