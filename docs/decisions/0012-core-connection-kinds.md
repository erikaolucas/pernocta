# ADR 0012: Three core connection kinds, isolation, and one-way ports

**Status:** superseded by [ADR 0013](0013-ports-parents-isolation.md) (2026-10-16). Kept as
the record of the intermediate design: kinds as effects in the type system, three kinds
including `abstracts`.
**Supersedes:** types.md T-7 (the roots `data` and `dependency`).
**Amends:** [ADR 0009](0009-core-is-format-agnostic.md). The core now defines these three
kinds, as well as `any` and `nothing`; they are technology-neutral, so the core stays
agnostic.

## Context

Protocols formed a hierarchy with two roots, `data` and `dependency`, and a standard plugin
was to carry a broad vocabulary (`call`, `message`, `stream`, `request`, `event`, …). Review
found the vocabulary too broad for the core and its roots too coarse. A function call, for
example, both causes the callee to run and hands it data, so it doesn't fit under a single
root. Review also found that what a model *rules out* is as important as what it allows.

## Decision

### 1. Three connection kinds, as effects in the type system

| Kind | Meaning | Examples | Its inverse (not separately named) |
|---|---|---|---|
| `triggers` | Causality: the producer causes the consumer to act. Carries no data itself | An interrupt, a signal; combined with a payload for a call or a request | *watches* |
| `depends` | A passive requirement: a value or fact the producer holds affects the consumer, without causing it to act | A build requirement, a conditional on configuration, reading shared state, development order | *provides*, *is public to* |
| `abstracts` | Templating: the consumer is an instance or refinement of the producer | Inheritance, instantiating a generic or template | *instantiates* |

- **The kinds are effects carried by types.** A connection's carried type states which kinds
  it has, so a call is causal *and* carries data: roughly "`triggers`, with this payload".
  The exact notation is in types.md.
- **Protocols no longer need to refine one root.**
- **Permission semantics.** A type permits only the kinds it lists, and a type that permits
  fewer kinds is a subtype of one that permits more. A port that accepts a payload without
  listing `triggers` therefore rejects being triggered. An absent type is still ⊤: every
  kind, any payload (P14).
- **A connection's place in each graph follows from its carried type.** It is definitely in
  the `triggers` graph if its lower bound has that effect, and possibly in it if its upper
  bound allows it. The same holds for the other two kinds, so graph edges are three-valued
  and grade like everything else.
- **One name per relation.** Inverse directions get no names of their own: the direction is
  fixed by the connection, from the producing port to the consuming port.

### 2. Each kind has an isolation, and isolation is about whole graphs

| Kind | Isolation | What it protects |
|---|---|---|
| `triggers` | **A does not cause B**: no `triggers` path from A to B | Control-flow encapsulation |
| `depends` | **B is independent of A**: no `depends` path from A to B, so nothing A holds can affect B (*noninterference* in information-flow security) | Data encapsulation |
| `abstracts` | **B does not derive from A**: no `abstracts` path from A to B | Template and inheritance encapsulation |

- **Isolation is a statement about paths, not elements, and not a type complement.** "B
  does not derive from A" doesn't mean B *couldn't* fit A's template; it means no chain of
  `abstracts` connections leads from A to B.
- **Isolation constraints are top-level.** They are not part of type expressions.
- **Isolation is not filtered by type.** "No path carrying `json:object` from A to B" would
  promise more than it can keep: the same information can travel in another form.

### 3. Ports are one-way

A port either **produces** or **consumes**, never both. Where a protocol is bidirectional
(a request and its response), each side has two ports. This follows from "a port has one
job" (types.md T-4).

### 4. A minimal standard vocabulary

The core defines only `any`, `nothing`, the three connection kinds, and the top element kind
`unit`. Everything else comes from **topic plugins**, each organised around one idea. For
example:
- development and build dependencies
- messaging (requests, responses, events, errors)
- architectural patterns (MVC, client-server, layered)
- concurrency (queues, locks, threads)

There is no catch-all "standard" plugin.

## Consequences

- Port records change from `sends` and `accepts` to a `direction` and a single type
  (record-format revision in slice 1 step 3).
- The type language gains effects with permission semantics. The notation is still to be
  fixed (types.md §7); a dedicated operator may be clearer than reusing `&`.
- The three graphs used by checks and isolation are the `triggers`, `depends` and
  `abstracts` graphs, derived from carried types. They replace the earlier G_init, G_data
  and G_dep.
- Open points are tracked in [core-architecture.md §6](../design/core-architecture.md#6-slice-1-in-five-steps),
  step 3.
