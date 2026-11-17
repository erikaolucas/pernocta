# Founding Document

> Working name: **pernocta**
> Status: accepted, 2026-10-11. Changing a principle in this document requires an
> architecture decision record (ADR) in `docs/decisions/`.

## 1. Purpose

*(Amended by [ADR 0034](decisions/0034-vertical-slices-cli-first.md).)*

Developers increasingly work alongside LLM agents that write much of their code. Reading
that code line by line does not scale, but the developer still needs to understand
and steer the system. pernocta's first aim is to **nudge whoever works on a codebase,
person or agent, toward good long-term systems-engineering decisions by default**:
structure that stays flexible, open, maintainable and testable. It does that by letting a
developer and an agent see, discuss and change the codebase at the level of **intent** and
**structure**, examining code only when needed. A nudge is a default, a cost shown when it
is incurred, or a graded finding; never a refusal or a rewrite (P2).

The second aim runs through every feature: **work well with the tools around a project.**
That includes connecting software together: components inside a project, and the project
to the libraries, services and tools around it.

## 2. The three layers

Pernocta works on three kinds of object, each at a different level of abstraction.

| Layer | What it holds | Example |
|---|---|---|
| **Requirements** | Natural-language statements of intent and constraint: what the software must do, and why | "Sessions expire after 30 minutes of inactivity." |
| **Structure** | The elements that organise the software (components, interfaces, data types, processes, external systems) and the relations between them | `SessionStore` component, which provides the `SessionRepository` interface and depends on `Redis` |
| **Code** | The implementation: source files and the symbols in them | `src/auth/session.py::SessionStore.refresh` |

The layers are connected by typed links:

- **satisfies**: structure element → requirement
- **binds**: structure element → code symbols, modules or paths
- **verifies**: test → requirement or element
- **references**: requirement or element → external document
- **relates**: structure element → structure element (depends on, provides, consumes, …)

## 3. Principles

### P1. Each layer is the source of truth for one thing

- **Code is the truth for behaviour.** It is edited, never regenerated wholesale from
  structure or requirements.
- **Requirements are the truth for intent.**
- **Structure is half extracted and half authored.** Symbols, calls and imports are
  extracted from code. Grouping, roles, planned elements and links to requirements are
  authored by people or agents.

Forward development means an agent editing code *scoped to* a structural element, with
the linked requirements as acceptance criteria. It does not mean generating code from
diagrams. Round-trip model-driven tools failed on exactly that point.

### P2. Drift is shown, never silently reconciled

When the authored structure and the code disagree, pernocta reports the disagreement as a
finding the user can act on. It never rewrites either side to make the disagreement go
away.

### P3. Plain text in the repository is the source of truth

Requirements, structure and configuration live as text files in the project's own
repository. Branching, merging, review, blame and history then come from git without
extra work. Any database is a derived index: it can be deleted and rebuilt, and it is
never committed.

### P4. Connect, don't rebuild

*(LikeC4 removed from the list by [ADR 0002](decisions/0002-structure-format.md) as the
structure format, and added back by [ADR 0027](decisions/0027-exported-diagrams-gui-paused.md)
as the primary diagram format.)*

Before building a capability, survey what already exists. Adopt open standards and
established tools wherever they fit: MCP, Tree-sitter, SCIP, LikeC4, Mermaid, SARIF,
Agent Trace, SPDX, OpenAPI, protobuf. Hand off to existing tools such as git hosts,
CI, issue trackers and coding agents. pernocta builds the layer that joins them and as
little else as possible.

### P5. Integration is guided, incremental and non-invasive

It must be easy to connect an existing repository to pernocta, and to connect a
pernocta project to any tool or service pernocta supports. Every integration follows
the same pattern:

1. **Detect**: find what is already present (languages, manifests, CI, docs, agents,
   trackers).
2. **Propose**: show exactly what will be configured and which files will be written.
3. **Apply**: write the change only after confirmation; a dry run is the default.
4. **Verify**: check that the integration works end to end (`pernocta doctor`).
5. **Remove**: every integration can be disconnected cleanly.

Adoption never requires editing source code. A team can adopt one layer at a time, for
example structure without requirements, or requirements without a GUI. Secrets never
go into the repository.

### P6. The API is the product

*(Amended by [ADR 0034](decisions/0034-vertical-slices-cli-first.md).)* The command line
is the primary interface, modelled on git: it reports on structure as git reports on
files. The MCP server is the second interface over the same operations. Anything one can
do the other can, unless the operation belongs to one interface. Operations register
themselves with the API, and each interface presents what is registered.

### P7. The core is deterministic

Parsing, indexing, linking, drift detection and export are deterministic and run
without an LLM. LLM-driven work, such as proposing structure for an imported codebase
or drafting requirements from documentation, happens in agents that use the core
through MCP. The core can therefore be tested, cached and trusted in CI.

### P8. Humans approve intent

Agents may propose requirements, structure and links, but people accept them. Every
requirement and element records who created it and who accepted it, whether that was
a person or an agent, and which model.

### P9. Incomplete is a valid state

A **planned** element has no implementation yet. An **orphaned** implementation is not
yet connected to anything. **Unmapped** code belongs to no element. All three are
normal states in a project under development and are displayed as such. They are not
errors.

### P10. Language-, format- and protocol-agnostic core

*(Amended by [ADR 0009](decisions/0009-core-is-format-agnostic.md),
[ADR 0014](decisions/0014-packs.md) and [ADR 0020](decisions/0020-reading-code.md).)* The
core has no built-in knowledge of any programming language, data format, protocol,
type-source format or version scheme. It may carry language-neutral parsing machinery and
third-party grammars, which it applies only as a pack directs: a language with no pack is
not read at all. All of them come from packs: language packs map code onto language-neutral element kinds;
protocol and type-source packs describe how elements connect; cross-language connections are modelled explicitly through boundary artifacts
(API schemas, protobuf, SQL schemas, queue topics, FFI declarations), which are
first-class type sources: the types that connections carry are defined in them
([ADR 0011](decisions/0011-type-sources.md)).

### P11. Structure kinds are extensible

*(Amended by [ADR 0014](decisions/0014-packs.md).)* A structure kind is defined by an
**interface**, a **verification method**, and optionally a **binding to an external
tool**. New kinds (optimisable slots, delegated services, model calls, invariants,
migrations, …) are added in packs without changing the core: their definitions are data,
and any verification that data can't express is the pack's code.

### P12. Low ceremony or nothing

If keeping structure and requirements in sync becomes a chore, the product has failed,
however good the features are. Maintenance cost is measured from the start. The
model has to be cheaper to keep current than the documentation it replaces.

### P13. The project stays useful without pernocta

The files are readable by people and by any agent without pernocta installed. If a team
stops using pernocta, it keeps a repository with useful, human-readable architecture and
requirements documentation.

### P14. Declarations denote sets

*(Added by [ADR 0008](decisions/0008-declarations-denote-sets.md).)* Every element, port,
connection and version in the structure layer stands for a set of allowed members, not one
member. A model is legitimate while some concrete system satisfies all of it; saying less
means a larger set; binding to code or to known implementations narrows the sets. Checks
report how sure they are (safe, possible mismatch, known mismatch, impossible) instead of
forcing a pass or fail on partial knowledge.

## 4. Non-goals

- **Not an editor, in the MVP.** The first-class GUI is a local web app served by the
  core; host integrations (VS Code first) embed it and use host-native features rather
  than duplicating them ([ADR 0007](decisions/0007-browser-first-frontend.md)).
- **Not a coding agent.** pernocta gives existing agents (Claude Code, Cursor, Cline, …)
  context, scope and verification.
- **Not a project-management system.** Jira, Linear or GitHub Issues remain the source
  of truth for schedules and assignments; pernocta links to them and syncs status.
- **Not a code generator from diagrams.** See P1.
- **Not a compliance-traceability suite.** Compliance-grade tools exist. pernocta may
  export to them, but it is designed for day-to-day development with agents.

## 5. Success criterion

The defining test, applied at the month-six gate: after a month of agent-driven work on
a real repository, **does the structure stay in sync without becoming a chore, and does
it measurably help developer and agent work together?** If the answer is no, later
features do not matter, and the project changes course.
The gate also asks whether the coupling of the projects pernocta models falls, or stays
low, as they grow ([ADR 0034](decisions/0034-vertical-slices-cli-first.md) §7).

## 6. How decisions are made

- Significant decisions are recorded as ADRs in `docs/decisions/NNNN-title.md` (context,
  options, decision, consequences).
- Phase plans live in `docs/phases/`. A phase ends when its exit criteria are met, not
  on a date.
- When a principle and a convenient shortcut conflict, the principle wins unless an ADR
  says otherwise.

## 7. Glossary

| Term | Meaning |
|---|---|
| Element | A unit of structure: component, interface, data type, process, external system, … |
| Binding | The link from an element to the code that implements it, anchored to symbol identity rather than line numbers |
| Planned | An element with no binding yet |
| Orphaned | Bound code with no connections to the rest of the structure |
| Unmapped | Code not bound to any element |
| Drift | A disagreement between authored structure and extracted structure |
| Boundary artifact | A type source that defines what crosses a cross-process or cross-language connection (OpenAPI, protobuf, …) |
| Integration | A guided connection to an external tool or service, following the P5 pattern |
| Index | The derived, rebuildable local database of symbols, edges and findings |
