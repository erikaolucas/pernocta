# ADR 0033: Descriptions

**Status:** accepted (2026-11-13, project owner, who added invariants and views).
**Amends:** structure-format D-2 and §9 (`notes` left out of MVP builds). **Asked for
by:** the friction log, 2026-11-13, "pernocta models itself".

## Context

When pernocta modelled itself, it couldn't say what an element is for. C4 asks for a short
description of every element and relationship, and the self-model mimics C4 with project
kinds (`custom.container`, `custom.component`, …). Those kinds declare
`attrs.description`, typed `any`, as a stand-in. Ports, connections and types have no
attributes a kind could declare, so their names carry all their meaning. Kinds and domains
already have a `description` (record-format §3.6, §9).

A description is the first thing an agent reads to judge whether an element is the one a
change belongs to. `context_for_change` and `get` show a name, a path and kinds. For
`core.check`, those say less than one sentence would. `list`'s `query` already matches a
record's description, where it has one (api.md §4.4).

Two earlier decisions hold prose back:

- **D-1:** the structure layer is formal, and natural language lives in requirements.
- **D-2:** prose in structure is non-authoritative `notes` metadata, left out of MVP builds.

A description says what a thing is. A requirement says what must hold. D-1 still holds for
the second, and D-2 already called the first non-authoritative. What has changed is that
MVP is built, and it is used without the prose.

## Decision

1. **`description` is an optional field** on elements, ports, connections, invariants,
   views and types, as it already is on kinds and domains. It is a string of plain prose,
   with inline Markdown allowed. It should be one or two sentences: what the thing is for,
   in the terms a reader of the code would use. Longer text belongs in a requirement or a
   document, which `satisfies` or a link in the text can point to. Instance records (`T-`)
   get none, since they only name their template.
2. **It is non-authoritative (D-2):**
   - no check reads it;
   - no conformance rule compares it, so a template image may say something else;
   - nothing the core derives depends on it;
   - no finding asks for one where it's missing (ADR 0031 §2: ceremony is opt-in).

   It stays deterministic data: pernocta stores and shows it, and never writes or
   rewrites it.
3. **It is shown where a record is read:**
   - `get` and `context_for_change` (in its rendered record);
   - `show` and the CLI's text;
   - `list`'s `query`;
   - the exporters (ADR 0027): LikeC4's `description`, and Mermaid's C4 description
     argument.
4. **Templates:** a template record's description is copied to its images by
   `use_template`, as the starting text, and is free to change afterwards.
5. **Written like any field:** it is set through `create` and `update`, and kept in
   canonical form. One with line breaks uses TOML's multi-line basic string, so a change
   is a minimal diff.
6. **Not added:** a display title beside `name`, `notes`, and per-field prose. `technology`
   stays a kind's attribute, as C4's notation treats it as one.

## Consequences

- **The format:**
  - record-format revision 15: the `description` rows;
  - the JSON Schemas are regenerated;
  - structure-format D-2 and §9 are marked amended by this ADR;
  - record-format §11 no longer lists `notes`.
- **The API:** api.md §4.3 and the MCP `create` description mention the field. The
  rendered record in `context_for_change` carries it, which bounds its size like any
  other field.
- **pernocta's own model:**
  - its kinds drop `attrs.description`;
  - its 24 elements move their descriptions to the field;
  - its ports and connections gain one where the name isn't enough.
- **Prose can go stale.** Nothing checks a description against the code, and nothing
  will without a friction-log entry that shows the cost.
- **Measured by** (ADR 0031):
  - the share of elements, ports and connections with a description in pernocta's and
    quakelog's models;
  - the friction-log entries where a description was wrong or misled an agent;
  - in the December evaluation, whether agents choose the right element for a task more
    often with descriptions than without, from the same model.

## Added on implementation

- **Decision 5 changed: one line, not multi-line strings** (2026-11-13). A multi-line
  string would need exceptions to the canonical form:
  - C1, which forbids tabs and trailing whitespace;
  - C6, which forbids multi-line strings;
  - the loader's record locator, which finds records by a line reading `[[element]]`
    and would take such a line inside a description for a record.

  A description is a sentence or two, so it stays one basic string, with a line break
  escaped as `\n`. A change to it is still a one-line diff.
- **Field order:** `description` is each record's last field, before its dotted tables, as
  on kinds.
- **Where it shows:**
  - `get` and `list`, whose items carry a record's `description` beside its `name`;
  - `context_for_change`, in the rendered record, on each port, and on each neighbour,
    since what a port carries and what a neighbour is for are what a change must keep
    working with;
  - the CLI's `--description` on `element add` and `edit`, `port add` and `edit`,
    `link` and `invariant add`.

  The exporters are not written yet (ADR 0027).
- **`use_template`** copies a template record's description to its image. Template checks
  never read it, so an image may say something else.
- **pernocta's own model** was changed through the MCP server, in 61 `update` calls:
  - its 24 elements moved `attrs.description` to the field;
  - its kinds dropped the attribute;
  - 13 of its 28 ports, 6 of its 14 connections, its 9 types, 3 views and its
    invariant gained one.
