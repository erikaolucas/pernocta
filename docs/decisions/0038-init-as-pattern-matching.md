# ADR 0038: Guided init as graded, interactive pattern matching

**Status:** accepted (2026-12-04, project owner; proposed 2026-11-20). Implemented in the
stages under Consequences.
**Amends, when accepted:** [ADR 0030](0030-two-languages-import-edges-ci-gate.md) §7
(guided onboarding proposes structure finer than one element per package, without an
LLM), and ADR 0030 §2 with [ADR 0020](0020-reading-code.md) §5 (calls and data flow are
read from syntax, as imports are, without waiting for SCIP).
**Asked for by:** the project owner, 2026-11-18 ("it sounds like the init algorithm is
pattern matching the templates/families to the extracted shape of code"), and 2026-11-20:
all three graphs will have to be extracted; matches are graded; init becomes interactive,
with a person or an agent choosing among candidates; and 2026-12-04: init starts from a
directory of interest and shows its boundary first, since what code depends on, exposes
and is used by is an early step in deciding its structure.
**Friction log:** 2026-11-16 (pernocta's slices took about 85 MCP calls, written as a
script); 2026-11-17 (hand-lifted dependencies went stale within days; extracted ones
don't).
**Builds on:** [ADR 0037](0037-templates-for-architectures.md) (the primitives),
[ADR 0029](0029-structural-diffs.md) §4 (proposals and `apply`),
[ADR 0031](0031-measurement-before-features.md).

## Context

- ADR 0030 §7's `init --guided` detects languages and packages and proposes one element
  per top-level package, bound by package. Finer structure is left to phase 4's
  LLM-assisted import. The core runs no LLM (P7), and people accept intent (P8).
- **Levels.** pernocta's lifted imports, computed on 2026-11-18, give 31 elements and 109
  edges. With the one cycle in the kernel collapsed, they fall on 9 levels (glossary,
  *level*), and 53 of the 82 edges between components skip a level. The interfaces and the
  operations sit side by side: imports don't order them. Only `trigger` does, through
  registration (ADR 0034 rule 3, slices register themselves).
- **Patterns.** Each of the 61 patterns in the research note is a set of rules over
  `requires`, `trigger` and `data`. Dependency inversion is where `trigger` and `requires`
  disagree: a part triggers what it doesn't require.
- **Data-oriented code** shows its architecture in its `data` and `trigger` graphs more
  than in its imports (project owner).
- **One part of a repository.** A person may want pernocta for one subsystem only. Init
  over the whole repository asks about all of it first, and a model of one directory loses
  the directory's boundary: imports of code that no element owns aren't lifted (glossary,
  *lifting*).

## Decision

### 1. Init proposes structure by matching templates

Inside the directory it is given (§9), for each parent of a containment tree, init lifts
the extracted graphs to the parent's children and matches the architecture pack's
primitives (ADR 0037 §6) against them. A
match is a proposed instance: which children image which template records, and the
invariants the instance brings. Architectures are found as compositions: several
instances over the same children, and instances inside images.

### 2. All three graphs are extracted

Language packs read them from syntax, as they read imports (pack-api §10), with targets as
guesses that the project's definitions decide:

- `requires`: imports. Done.
- `trigger`: calls; starting a thread, task or process; registering a callback or a
  handler; emitting an event.
- `data`: arguments and results that cross an element's boundary; reads and writes of a
  shared store; putting on and taking from a channel (§4).

The `edges` capability gains `calls(file)` and `flows(file)`. SCIP or a type checker can
make them precise later, behind the same capability. The core lifts them as it lifts
imports.

### 3. Extracted edges are graded (P14)

An edge the code certainly has is definite: a call resolved to one definition. One it may
have is possible: a call through an interface or a callback, dynamic dispatch, a message
on a topic. Lifting forgives much of the imprecision, because init needs to know which
elements interact, not which functions.

### 4. Concurrency goes through channels

Between threads, tasks and processes, a producer and a consumer never name each other:
they share an object. Each concurrency primitive a pack recognises (a queue, an executor,
a thread's target, an event bus, a variable a lock guards) becomes a node of its own,
named by where it is created. So producer → channel → consumer is two edges, each visible
in one place. Starting a thread or a task is a `trigger` edge to its target. What a pack
can't resolve is a possible edge, never an absent one. Which primitives exist is the
packs' knowledge: `threading`, `asyncio`, `multiprocessing` and `queue` in Python, or
`EventEmitter` and `worker_threads` in Node.

### 5. Containment comes first

The package tree is the first candidate for the containment tree. Where it is flat,
clustering the three graphs proposes groups. Once a parent's children are chosen, matching
is local to that parent.

### 6. Each primitive has a standard way to find it

| Primitive | Found by |
|---|---|
| `layers`, `pipeline` | collapsing cycles, then longest-path levels with their slack (Parnas); strict when no edge skips a level |
| `independent` | children with no edges among them (an antichain); each level is one |
| `hub` | a child that every path between the others passes through (a separator) |
| `gateway` | a child that dominates a group from the rest (dominator trees; Lengauer and Tarjan 1979) |
| `modules` | for each child, the part of it through which everything else enters it |
| `inversion` | `trigger` against `requires`: a triggers b, and b requires a, but a doesn't require b |

Names and framework markers, which packs know (`adapters/`, a route decorator, a plug-in
entry point), raise or lower a candidate. They never decide alone.

### 7. Matches are graded and ranked

- A candidate comes with the edges it explains, the edges that would break it (each one a
  finding once it is accepted, such as D10 for `requires`), and the records it would add.
  Those include the summary connections, and their ports, that its crossing connections
  need between siblings ([ADR 0039](0039-apis-as-types.md) §1): one for each pair of
  siblings and direction, as G11 (a crossing connection no summary holds) would propose.
- Candidates are ranked by what they explain for what they cost: the fewest records for
  the most edges explained (minimum description length), within the ceremony budget
  (ADR 0031 §2).
- A candidate with exceptions is still proposed: "vertical slices, except these three
  imports". Ties stay ties.

### 8. Init is interactive

- Candidates are shown one parent at a time, ranked, with their evidence and exceptions.
  The person, or an agent, chooses, and each choice narrows what is matched next.
- A choice is a proposal (ADR 0029 §4): `diff` shows what it adds and which findings it
  brings, and `apply` writes it as one batch. Elements for existing code get
  `lifecycle_status = "implementation"`. Choosing a candidate is accepting its intent
  (P8).
- On the command line, `pernocta init --guided` asks. Over MCP, the candidates are a
  tool's result, and an agent chooses or asks the person. The core computes and ranks the
  candidates, deterministically (P7); an agent names and chooses.
- Init can stop and resume: what was chosen is written, and init on a partly modelled
  project matches only the parents not yet decided.

### 9. Init starts from a directory, and shows its boundary first

- **A directory.** `init --guided` takes a directory, the project root by default, and so
  does the MCP tool. Init proposes structure inside it (§1, §5) and asks nothing about the
  rest of the repository.
- **Its boundary first.** Before any candidate, init shows the edges that cross between
  the directory and the code outside it, from the extracted graphs (§2), graded as §3
  grades them:
  - its **dependencies**: what the code inside requires, triggers or sends data to
    outside, with third-party packages listed apart;
  - its **exposed API**: the definitions inside that code outside names;
  - its **users**: the files outside that name them.

  What a part needs, what it offers and who relies on it come before deciding its
  structure.
- **The boundary is proposed too** (§8): an element for the directory, with ports for what
  it needs and what it offers, and one element for the rest of the code, bound by path,
  so that imports across the boundary are lifted (ADR 0030 §4) and a new one is reported
  as D2, an undeclared dependency. Whether that element is `external`, which leaves it
  out of the measures, is the person's choice.
- **Requirements judge.** The person or agent choosing (§8) weighs the boundary and the
  candidates against the project's requirements.

## Consequences

- **Stages:**
  1. Over `requires`, which is extracted now: the boundary (§9); and levels and
     independence, candidates for `layers`, as plain invariants until ADR 0037 §5, and
     for `independent` (ADR 0037 revision A).
  2. `trigger` edges for Python and TypeScript; then `inversion`, `hub` and `gateway`.
  3. `data` edges and channels; then `pipeline` and `modules`.
- pack-api §10 (`calls`, `flows`) and the pack API's next minor version; the Python and
  TypeScript packs;
  cli.md `init --guided`; an MCP tool for candidates; the `architecture` pack. Phase 4's
  LLM-assisted import shrinks to naming and choosing.
- **Measured by** (ADR 0031):
  - the rank of the candidate chosen, per parent (mean reciprocal rank), on pernocta,
    quakelog and the test repositories ([test-repos.md](../test-repos.md));
  - the time to a first model with structure on an existing repository, against ADR 0030
    §7's ten minutes;
  - on one directory, the findings a first model reports about code outside it: none is
    the aim;
  - records per thousand lines of what init writes, against the ceremony budget;
  - the share of extracted edges that accepted instances explain, and the findings at
    acceptance;
  - for `trigger` and `data`, the extracted edges a person judges wrong in the replay
    harness (ADR 0031 §3), before their gradings are tuned.
