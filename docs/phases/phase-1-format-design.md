# Phase 1: Format Design

**Duration:** about 1 month · **Team:** 2–4 · **Depends on:** nothing · **Feeds:** Phase 2

## Goal

Define the on-disk formats for requirements, structure, bindings and integrations, and
show that they work by modelling real repositories **by hand**. Hand modelling exposes
what the formats can't express before any engine depends on them, and it produces the
golden fixtures Phase 2 is tested against.

No product code is written in this phase beyond throwaway validation scripts.

## Deliverables

1. **Format specification** (`docs/spec/`) with a JSON Schema for each file type.
2. **ADRs** for the decisions listed below (`docs/decisions/`).
3. **Hand models** of three test repositories (roles A, B and C in
   [test-repos.md](../test-repos.md)), each with modelling logs.
4. **Integration manifest format**, so that guided integration (FOUNDING P5) is part
   of the design from the start.
5. **Phase 2 readiness review**: a short write-up of what changed in the formats during
   modelling and what remains open.

## Decisions to make (one ADR each)

| # | Decision | Recommended starting position |
|---|---|---|
| 0001 | Source-of-truth model | **Decided** ([ADR 0001](../decisions/0001-source-of-truth.md)): files in the repo; SQLite as a disposable working store; provenance in commit trailers |
| 0002 | Structure format: adopt LikeC4 or define our own | **Decided** ([ADR 0002](../decisions/0002-structure-format.md)): pernocta's own canonical TOML records; LikeC4 dropped |
| 0003 | ID scheme for requirements and elements | **Decided** ([ADR 0003](../decisions/0003-ids.md)): `E-`/`P-`/`C-`/`R-`/`V-` + 8 Crockford base32 characters |
| 0004 | Symbol identity for bindings | **Decided** ([ADR 0004](../decisions/0004-bindings.md)): `path:` globs, or `<language-plugin>:<canonical symbol>` chosen by selection; SCIP deferred |
| 0005 | Directory layout | **Decided** ([ADR 0005](../decisions/0005-directory-layout.md)): visible `pernocta/` with `requirements/`, `model/`, git-ignored `.cache/` |
| 0006 | Engine implementation language | **Decided: Python** ([ADR 0006](../decisions/0006-engine-language-python.md)) |

### 0002: LikeC4 versus a custom format

> Decided by [ADR 0002](../decisions/0002-structure-format.md). This section is kept as the
> original plan.

LikeC4 is MIT-licensed and supports custom element kinds, nesting, metadata, views,
diagram rendering and an MCP server. Adopting it fits P4, but it has to hold pernocta's
extra data: bindings, `satisfies` links, element status, and provenance.

Spike both options on repo A and judge them on:

- Can bindings, `satisfies` links, status and provenance live in LikeC4 `metadata`
  blocks without awkward workarounds?
- **Format-preserving programmatic edits:** can the engine add a binding without
  reformatting the file? (LikeC4's language services expose an AST; check whether
  edits round-trip.)
- **Merge friendliness:** do two branches that each add an element to the same
  component merge cleanly?
- **Agent writability:** can an agent with no pernocta tooling edit the file correctly
  from a short description?

Fallback if LikeC4 doesn't fit: one YAML or Markdown file per element, plus an
exporter *to* LikeC4 so its renderer and MCP server remain available.

### 0003: IDs

Sequential IDs (`REQ-0042`) collide when two branches each create the next number.
Use an immutable random ID of 4–6 Crockford base32 characters with a type prefix
(`R-4K7Q`, `E-9MZ2`). The ID in the file is authoritative; the slug in the file name is
for readability only, and renaming a file never breaks a link.

### 0004: Symbol identity

A binding has to survive refactors that move lines and, ideally, files. Options, from
most to least precise:

1. **Symbol**: a SCIP symbol string with the version dropped, e.g.
   `scip-python python httpx . httpx/_client/Client#send().`
2. **Module or package**: covers everything inside it.
3. **Path glob**: `src/auth/**`. Coarse, but essential for a quick initial import and
   for languages without a SCIP indexer.

Phase 1 decides the textual syntax for all three and the rules for resolving them (for
example, more specific bindings win when an element and its child both match).

## Format sketches

These are starting points for the spec, to be revised during hand modelling.

### Layout

```
pernocta/
  pernocta.toml              # project config: languages, indexers, enabled integrations
  requirements/
    R-4K7Q-session-expiry.md
  structure/
    model.c4               # or one file per element, depending on ADR 0002
  integrations/
    github-actions.toml
  .cache/                  # git-ignored: index.db, indexer outputs
```

### Requirement

```markdown
---
id: R-4K7Q
title: Sessions expire after inactivity
kind: functional            # functional | quality | constraint | external
status: accepted            # draft | proposed | accepted | deprecated
priority: high
parent: R-2B8D
owner: "@erika"
references:
  - docs/security-policy.pdf#section-4
issues: [GH-112]
provenance:
  created_by: { kind: agent, id: claude-code, model: claude-opus-5-5 }
  accepted_by: { kind: human, id: "@erika" }
---

Sessions expire after 30 minutes without activity.

## Acceptance criteria
- A request with a session idle for more than 30 minutes is rejected with 401.
- Activity of any kind resets the timer.
```

### Structure element (fields, independent of the final syntax)

| Field | Notes |
|---|---|
| `id`, `name`, `kind`, `description` | `kind` comes from the base set below or from a plugin |
| `parent` | Nesting (system → component → module) |
| `status` | `planned` \| `active` \| `deprecated`. Bound, orphaned and unmapped are *derived* states, never stored |
| `provides`, `requires` | Interface elements |
| `satisfies` | Requirement IDs |
| `binds` | Symbol, module or glob references |
| `relations` | `{to, kind, label, evidence: extracted \| asserted}` |
| `references` | Documents |
| `provenance` | As for requirements |

**Base element kinds:** `system`, `component`, `module`, `interface`, `data-type`,
`process`, `store`, `external-system`, `actor`. Map these
onto C4 levels for export.

**Relation kinds:** `depends-on`, `calls`, `provides`, `consumes`, `reads`, `writes`,
`publishes`, `subscribes`, `implements`.

### Integration manifest

Every integration, built-in or plugin, ships a manifest that drives the
detect → propose → apply → verify → remove flow:

```toml
id = "github-actions-drift-gate"
title = "Run pernocta drift check in GitHub Actions"
detect = ["file:.github/workflows/*.yml"]
requires = []                                  # e.g. ["secret:JIRA_TOKEN"], read from env or keychain, never the repo
writes = [".github/workflows/pernocta.yml"]
config_schema = "schemas/github-actions.json"
verify = "pernocta doctor github-actions-drift-gate"
remove = { delete = [".github/workflows/pernocta.yml"] }
```

Phase 1 specifies the format and writes manifests (on paper) for the integrations Phase 2
will ship. Their implementation is Phase 2 work.

## Work plan

| Week | Work |
|---|---|
| 1 | Select and pin test repos (see [test-repos.md](../test-repos.md)). Write repo A. LikeC4 spike versus custom-format spike. Draft ADRs 0001, 0003, 0005 |
| 2 | Hand-model repo A completely. Draft spec and schemas v0. Decide ADR 0002 |
| 3 | Hand-model repo B (primary) and repo C (boundary). Log friction. Revise spec to v1 |
| 4 | Write a throwaway validation script against the schemas. Integration manifest format. ADRs 0004 and 0006. Readiness review |

### Hand-modelling protocol

For each repo:

1. Write 10–30 requirements from the README, docs and your own reading.
2. Write 20–60 structure elements, with relations and `satisfies` links.
3. Bind each element to code using the binding syntax.
4. Deliberately include at least one planned element and note any orphaned or unmapped
   code you find.
5. Log time spent per step, everything the format couldn't express, and every judgement
   call. These logs are the baseline for Phase 3's assisted import.
6. **Readability check:** give the model to someone who doesn't know the repo, ask them
   five architecture questions, and compare against reading the code alone.

## Exit criteria

> Revised 2026-10-13 (project owner). Hand modelling three repos and the readability check
> are **deferred**: modelling by hand without tools is too slow to learn enough from at
> this stage. They return once the core can write models; quakelog, built forward, is the
> first fixture. JSON Schemas are generated from the core's data model (ADR 0002), so they
> arrive with the first core slice instead of before it.

- Spec v1 covers requirements, structure records, bindings, config and integration
  manifests. *Drafted: [record-format.md](../spec/record-format.md), awaiting review.*
- ADRs 0001–0006 are accepted.
- No open format question blocks Phase 2's engine work.
- ~~Three repos are hand-modelled and pass schema validation; modelling logs are
  written.~~ Deferred.
- ~~On at least two repos, the readability check shows the model answering architecture
  questions faster than reading the code.~~ Deferred.

## Risks

| Risk | Mitigation |
|---|---|
| Hand modelling takes so long that the formats look too heavy | That is a real signal (P12). Simplify the formats rather than push on |
| LikeC4 can't hold pernocta's data cleanly | Fall back to the custom format with a LikeC4 exporter |
| Formats are designed around one language | Repo C must use a different language from repo B |
| Bikeshedding over syntax | Limit each ADR to a week; schemas matter more than surface syntax |
