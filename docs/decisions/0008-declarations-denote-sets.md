# ADR 0008: Declarations denote sets (partial knowledge)

**Status:** accepted (2026-10-13, project owner)
**Adds:** FOUNDING principle **P14**.

## Context

pernocta must stay useful while knowledge of a system is partial: during development,
when design decisions are still open, and wherever external parties (services, libraries,
hardware, language and protocol versions) are not fully known or may change. Modelling
code into precise structures before it fits them ("shoehorning") is explicitly unwanted
(SF3 in [structure-format.md](../spec/structure-format.md)).

## Decision

Every declaration in the structure layer denotes a **set of allowed members**:

- an element, a set of possible implementations
- a port, a set of possible protocols, roles and payload types
- a connection, a set of possible protocol instances
- a version or version range, a set of possible versions

Rules:

1. **A model is legitimate while at least one concrete system satisfies all of its
   declarations.**
2. **Defaults are non-restrictive (⊤).** Saying less means a larger set.
3. **Knowledge narrows sets.** Binding to code or to a known external implementation
   narrows an element's sets, which constrains its connections.
4. **Perfect knowledge is singletons.**
5. **Checks are graded**, not pass/fail: safe, possible mismatch, known mismatch,
   impossible. A question that is undecidable in some domain is reported as possible,
   with the reason.

The representation proposed in [partial-knowledge.md](../spec/partial-knowledge.md)
(intervals `[must, may]` over pluggable domains, the propagation rules, explicit ports) is
the starting design. It can be refined without a new ADR as long as rules 1–5 hold.

## Consequences

- FOUNDING gains **P14** (below), and the checker's findings become graded.
- **Ports are always explicit.** A connection given without ports gets fresh
  most-general ports, written out in the files ([ADR 0010](0010-tool-written-model-files.md)).
- **Version ranges are sets.** A range on an implementation language (`python>=3.10`),
  a protocol (`http@1.x`) or an external API version is knowledge ambiguity the checker
  tracks, like any other set.
- The plugin interface for domains (⊤, ⊥, meet, join, three-valued inclusion and
  emptiness, witnesses) is part of the core from the first release. Individual domains
  can be added later ([ADR 0009](0009-core-is-format-agnostic.md)).

**P14 text, as added to FOUNDING:**

> **P14. Declarations denote sets.** Every element, port, connection and version in the
> structure layer stands for a set of allowed members, not one member. A model is
> legitimate while some concrete system satisfies all of it; saying less means a larger
> set; binding to code or to known implementations narrows the sets. Checks report how
> sure they are (safe, possible mismatch, known mismatch, impossible) instead of forcing
> a pass or fail on partial knowledge.
