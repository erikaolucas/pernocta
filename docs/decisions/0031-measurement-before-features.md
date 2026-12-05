# ADR 0031: Measurement before features

**Status:** accepted (2026-11-10, project owner, who confirmed the ceremony targets of §2).
**Builds on:** FOUNDING P12 (low ceremony or nothing) and §5 (the month-six gate);
[phase 2](../phases/phase-2-engine-cli-mcp.md) "Testing and measurement";
[test-repos.md](../test-repos.md) "What to record during hand modelling".

## Context

FOUNDING §5 judges the project on one question: after a month of agent-driven work on a
real repository, does the structure stay in sync without becoming a chore, and does it
measurably help? Phase 2 named the instruments: a replay harness for drift noise, an agent
evaluation, dogfooding, and a friction log from quakelog's plan. None exists. In their
place the project has produced twenty-five ADRs, a three-valued type system, templates with
conformance, invariants, and a layout engine, with no usage behind any of it.

One number is already available without instruments. The spec example models a five-module
program of 292 lines with 58 records: 14 elements, 16 ports, 8 connections, an invariant,
2 types, a kind, a view and 15 template records. That is about 200 records per thousand
lines of code (corrected on acceptance from an estimate of 150). The documentation
it replaces is a README table of five rows.

## Decision

### 1. The friction log

`docs/friction-log.md`, dated entries, written at the end of every slice step and every
modelling session on quakelog or on pernocta itself. Each entry records what was modelled,
the minutes spent, the records written, what the format could not say, which findings were
noise and which were useful, and what the agent did with the MCP tools. It is the primary
input to every ADR after this one.

### 2. The ceremony budget

- **A complete minimal model is elements only:** a name, a parent and a binding, with
  `satisfies` where a requirement exists. Ports, kinds, types, templates, invariants and
  `affected_by` are opt-in refinements. A check never demands them (structure-format SF3,
  restated here as policy), and every finding on their absence is at most info.
- **The metric is records per thousand lines of bound code,** reported by
  `pernocta check --stats` beside the counts of elements, planned, unmapped and findings.
- **Targets** (project owner), to be revised only from the log: a coarse model at most 3 records per
  thousand lines; a model with ports and connections on its boundaries at most 15. The
  spec example is rewritten to the second target or explained in the log.
- **Time to first model** on an existing repository: under ten minutes
  ([ADR 0030](0030-two-languages-import-edges-ci-gate.md) §7).

### 3. The replay harness

`tools/replay.py`: given a repository, a model, and a range of commits, check out each
commit, run `pernocta check`, and record findings per commit, with a column for a person's
judgement of each new finding as useful or noise. Its first subjects are quakelog and
pernocta's own history from the dogfooding commit (ADR 0028 §4) onward. Its first output
is the D1 to D4 false-positive rate; the tolerable threshold for D2 and D3 is agreed and
written into the log before ADR 0030's defaults are tuned.

### 4. The agent evaluation

In December 2026, after a month of dogfooding: a task set of six to ten changes each on
quakelog and on pernocta, run by the same agent with and without the MCP server, measuring
completion, files touched outside the proposal's scope, and tokens. Results go in the log
and decide what the tool descriptions and `context_for_change` change next.

### 5. Rules for what comes next

- **Every feature ADR from here states what it will measure** and where the number lands
  in the log. An ADR without a measurement is not accepted.
- **No new semantics until the log asks for it:** no new sort, set domain, kind of
  interval, template feature or invariant shape without a friction-log entry that could
  not be answered with what exists. Removing semantics, as
  [ADR 0026](0026-tree-model-and-instance-records.md) does, is always allowed.
- **The month-six gate is dated:** 2027-04-11, six months after FOUNDING was accepted. The
  evidence it is judged on is the log, the replay numbers and the evaluation, on quakelog
  and on pernocta itself.

## Consequences

- `docs/friction-log.md` is created with this ADR's acceptance as its first entry.
- `pernocta check --stats`; `tools/replay.py`; a `docs/evaluation/` directory for the
  December task set and its results.
- **Phase documents** gain a "measured by" line per step, pointing at the log.
- The spec example is either slimmed to the budget or kept as a deliberately detailed
  fixture with a note saying so.

## Added on implementation

**§2, `pernocta check --stats` (2026-11-13):** the API's `check` takes `stats`, the MCP
tool too, and the result adds the whole project's numbers, whatever the scope (api.md
§4.2, cli.md §5.2).

- **Records** are the project's own: `model/` by type, and all of `templates/` as one
  count. Requirements are intent, not structure, and packs aren't the project's.
- **Lines of bound code** are physical lines, blank lines and comments included: telling
  code from comments needs the language, which the core doesn't know (P10). A path
  binding counts its whole files, a symbol binding its definitions, and each line counts
  once.
- **Planned** follows the glossary: an element without children whose bindings name no
  code. Parents wrap their children (ADR 0013) and are neither bound nor planned.
- **External** elements, those with `attrs.external = true`, are counted apart and never
  as planned (project owner, 2026-11-13). `external` is an attribute, declared by the
  project's kinds, until its meaning settles enough to become a field.
- **Unmapped** is the number of files with D4.
- pernocta's own model: 83 records for 17,981 lines, 4.6 per thousand; 17 elements bound,
  6 external, none planned.
