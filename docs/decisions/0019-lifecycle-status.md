# ADR 0019: An element's lifecycle status

**Status:** accepted (2026-10-27, project owner).
**Amends:** structure-format D-5 (lifecycle statuses, deferred): elements gain one, as a
thin layer. **Defers:** ADR 0001's change journal and commit trailers.

## Context

Elements are planned before they are implemented (P9), and some are retired. Nothing in
the model says which stage an element is at, so checks can't tell a binding that names
code not written yet from one whose code has gone. P8 also asks that proposals wait for a
person's acceptance, which needs some state to hold.

How proposals are made, accepted and arbitrated is better designed from real usage than
in advance. So this ADR adds only the state, and leaves procedure out.

## Decision

### 1. `lifecycle_status`, on elements

| Field | Kind | Meaning |
|---|---|---|
| `lifecycle_status` | one of the values below | The stage the element is at. Absent: not stated |

| Value | |
|---|---|
| `proposed` | Suggested, not yet taken up |
| `planning` | Being planned |
| `requirements_analysis` | Its requirements are being worked out |
| `design` | Being designed |
| `implementation` | Being implemented |
| `testing` | Implemented, being tested |
| `deployment` | Being deployed |
| `maintenance` | In use, maintained |
| `deprecated` | Still present, to be retired |
| `decommissioned` | Retired: its code is meant to be gone |

- **Set like any other field,** by a person or an agent, from any value to any other. No
  transitions are enforced, and no procedure records who may change it.
- **Only elements have it** for now. Ports, connections and templates follow their
  elements.
- **Absent means not stated** (P14): any stage is possible, so checks that depend on it
  grade as possible.
- The name is not `phase`: elements' `phases` and connections' `phase` already mean
  build, load and run.

### 2. What checks do with it

The first use is grading a binding to code that doesn't exist (D1, ADR 0020):

| `lifecycle_status` | A binding that resolves to nothing is |
|---|---|
| `proposed` to `design` | expected: the code isn't written yet (info) |
| `implementation` to `deprecated` | an error (D1) |
| `decommissioned` | expected: the code is meant to be gone (info) |
| absent | a possible problem (warning) |

So P9's "planned element" is now an element before `implementation`, whether or not it has
bindings.

### 3. Authorship stays in git

Who created or changed an element, and who accepted it, is what git records, for the
foreseeable future. ADR 0001's change journal, the commit trailers it would produce, and
any `accept` command are deferred until usage shows what they need to do. Commits made by
agents usually say which model made them already (a co-author trailer).

## Consequences

- **record-format revision 10:** `lifecycle_status` on elements (§3.1); the D1 grading
  (§6, with ADR 0020).
- **The CLI and API** set it like any field (`element add|edit --lifecycle-status`), and
  `check` may later filter by it.
- **Not decided:** enforced transitions, who may change the value, statuses for other
  record types, and how proposals by agents are accepted (P8). Each waits for real use.
