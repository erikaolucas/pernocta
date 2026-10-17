# ADR 0001: Source of truth: files in the repo, a disposable database as working store

**Status:** accepted (2026-10-13, project owner)
**Records formally:** FOUNDING P1–P3. **Clarifies:** P8 (where provenance is recorded).

## Context

pernocta needs fast, transactional access to its model (queries, MCP, the GUI), which
argues for a database. The model also has to live alongside the code it describes, and be
versioned, branched, reviewed and merged with it. Git cannot diff or merge a database
file, and a database with its own versioning keeps a history separate from the code's.

## Options considered

| Option | Verdict |
|---|---|
| **Text files are authoritative; SQLite is the working store and index** | **Chosen** |
| A versioned database (for example Dolt) | Rejected: its branches and history are separate from the code's git history, and it needs its own server or binary |
| A committed SQLite file with custom git diff and merge drivers | Rejected: any clone without the drivers gets unmergeable binary conflicts |
| A database outside the repository | Rejected: the model would not travel with the code (P3) |

## Decision

| What | Authoritative form | Committed? |
|---|---|---|
| Intent | Markdown requirement files | yes |
| Authored structure (elements, ports, connections, protocols, kinds, views) | Canonical TOML model files ([ADR 0002](0002-structure-format.md)) | yes |
| Behaviour | The code | yes |
| Extracted structure (symbols, references, edges, extracted types) | None. Always derived from code by plugins | no, index only |
| Index and working store | SQLite in `pernocta/.cache/` | no (git-ignored) |
| Provenance: who created or accepted a change (P8) | Git history, plus **commit trailers** that pernocta adds | yes, in git |

**Write path.** Every change goes through the core API, whether it comes from the CLI,
MCP or the GUI:

1. Validate the change.
2. Apply it in a SQLite transaction.
3. Rewrite only the affected model files, in canonical form, atomically (write a temporary
   file, then rename).

The files and the database never disagree after a successful write.

**Refresh path.** Model files can change underneath pernocta: checkout, pull, merge,
rebase, or a hand edit. pernocta detects the change by content hash and re-imports the
file. When files and database disagree, **the files win**. Deleting `pernocta/.cache/` is
always safe.

**Concurrency.** One writer per working tree, enforced with a lock file, and any number
of readers. Separate worktrees (for example parallel agents) are separate working trees,
and git merges their results.

**Provenance.** pernocta keeps a journal of model changes in its cache: what changed,
through which interface, and on whose behalf (a person, or an agent and its model). A
`prepare-commit-msg` hook, installed as an integration (P5), turns the journal into commit
trailers. Acceptance is recorded the same way, as a trailer on a commit made by a person.

## Consequences

- P3 stands as written. This ADR is its precise form.
- **Requirement front matter no longer carries a `provenance` block.** Authorship of
  requirements also comes from git and trailers. The `extracted` mtbf requirements, which
  still have one, are a historical artifact.
- **Provenance needs a git integration.** Without the hook, `pernocta check` reports
  model changes that have no provenance trailers (info level).
- The trailer vocabulary should follow Agent Trace where possible (P4). That is detail
  for the integration, not this ADR.
