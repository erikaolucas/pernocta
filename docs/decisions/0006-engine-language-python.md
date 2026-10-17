# ADR 0006: The core is written in Python

**Status:** accepted (2026-10-13, project owner). Amended by [ADR 0014](0014-packs.md): pack
code is loaded from pack directories, not discovered through Python entry points.
**Supersedes:** the "TypeScript" starting position in
[phase-1-format-design.md](../phases/phase-1-format-design.md#decisions-to-make-one-adr-each).

## Context

Phase 1 reserved this ADR for the engine language, with TypeScript as the starting
position. TypeScript was suggested mainly because LikeC4, its language services and the
VS Code ecosystem are TypeScript.

Since then:
- The GUI moved to a browser-first web app ([ADR 0007](0007-browser-first-frontend.md)),
  so the core no longer has to live inside a VS Code extension host.
- The model's semantics moved into pernocta's own data structures
  ([ADR 0008](0008-declarations-denote-sets.md)), with LikeC4 used for notation.

## Decision

The pernocta core (loader, index, linker, checker, writer, CLI, MCP server) is written in
**Python**. The browser frontend remains web technology. Its language is a frontend
decision, not this one.

## Consequences

- Main libraries available:
  - MCP: the official Python SDK
  - Tree-sitter: `py-tree-sitter`
  - SCIP: generated protobuf bindings, or `scip print --json`
  - the index: `sqlite3` from the standard library
  - format-preserving YAML: `ruamel.yaml`
  - plugin discovery: Python entry points
- LikeC4 itself is TypeScript, so a Python core can't use LikeC4's language services
  in-process. How the core reads and writes the structure layer is a separate open
  decision (see [core-architecture.md](../design/core-architecture.md#2-blocking-decision-the-structure-source-of-truth)).
- The phase plans' TypeScript references are updated to point here.
