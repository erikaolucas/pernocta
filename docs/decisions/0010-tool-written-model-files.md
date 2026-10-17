# ADR 0010: Structure files are written by tools; no shorthand

**Status:** accepted (2026-10-13, project owner)
**Affects:** ADR 0002's evaluation criteria (Phase 1), and
[structure-format.md](../spec/structure-format.md) and
[partial-knowledge.md](../spec/partial-knowledge.md) (PT3).

## Context

Making ports always explicit (ADR 0008) would roughly double the text of a structure
file if a person or agent wrote it by hand. One option was a shorthand: connections
without ports, expanded by the loader into fresh general ports.

## Decision

1. **No shorthand.** Every port and connection is written out in full in the files. The
   loader accepts only the full form, and rejects anything else with a precise error.
2. **Structure files are written by pernocta**, through its CLI, MCP tools or GUI, not
   by hand. Agents change structure through MCP (P6). The writer emits a canonical,
   deterministic form, so edits produce minimal diffs.
3. **Files stay readable** (P3, P13). People and agents without pernocta can read them,
   and git review, blame and merge keep working. A hand edit (for example while
   resolving a merge conflict) is allowed but unsupported: it must be in the full form,
   and `pernocta check` reports anything else.

## Consequences

- The engine stays simpler: no desugaring, and one canonical form.
- ADR 0002's criterion "can an agent with no pernocta tooling edit the file correctly"
  is dropped. It is replaced by "is the file readable without pernocta, and does
  `pernocta check` catch any invalid hand edit".
- The writer and its canonical form are first-milestone work for the core: every model
  change goes through them.
- Merge conflicts in structure files may need tool support later (for example
  `pernocta merge`), because hand-resolving fully written-out files is tedious.
