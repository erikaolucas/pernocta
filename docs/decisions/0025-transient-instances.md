# ADR 0025: Transient template instances

**Status:** accepted (2026-10-29, project owner: declared on the template, called
"transient").
**Superseded** by [ADR 0026](0026-tree-model-and-instance-records.md) (2026-11-10): instances are records, never drawn as boxes, so `transient` is removed. Kept as history.
**Amends:** [ADR 0021](0021-views-and-scenes.md) §1 (which instance roots a view draws), as
revised in phase 3, step 4b.1. **Builds on:** [ADR 0017](0017-templates.md) (templates,
instance roots, several parents). **Format:** record-format revision 12.

## Context

An instance of a template has a root: an element whose `templates` entry names the
template's root (ADR 0017 §2). ADR 0021 first hid instance roots in every view. In review
(4b.1), the project owner asked for them to be drawn, so that `usgs_exchange` showed in the
spec example's root view. Drawn, they cluttered other views: in `quakelog`, the instances
of the `call` template (`cli_sync`, `sync_fetcher`, `sync_event_store`) became three
overlapping boxes around one connection each.

Some templates describe a structure worth seeing, such as a model-view-controller pattern;
others only pair two parties, a consumer and a producer, a client and a server, and a box
around each pair says nothing a connection doesn't. The project owner decided
(2026-10-29) that some instances should be **transient**: not drawn.

## Decision

1. **A template's root declares whether its instances are transient:** `transient = true`
   on the root element in a template context (a pack's `templates/`, or
   `pernocta/templates/`). Absent means not transient.
2. **An instance root may say otherwise:** `transient = true` or `false` on the instance
   root overrides its template. Absent follows the template. On any other element the
   field means nothing.
3. **A view doesn't draw a transient instance root as a box,** and it doesn't use up a level
   of depth: its members that belong nowhere else take its place, and members with another
   parent are drawn through that parent. Its connections are drawn between the members. No
   `elsewhere` badge names it. A view can still draw it as an outline (`instances`), and
   still name it in `elements` to draw it as a box.
4. **Whether a root is transient is worked out when the project is loaded,** with its
   templates, and kept with the model (`Model.transient`), since the template's root may
   live in a pack.

## Consequences

- **Record format, revision 12:** elements gain `transient` (record-format §3.1); the JSON
  Schema follows.
- **The spec example:** `call` and `usgs_fdsn_event` are transient. The root view draws
  `usgs_event_service` in place of `usgs_exchange`, connected to `quakelog`; `quakelog`'s
  view draws `cli`, `sync`, `fetcher` and `event_store` without the instances around them.
- **Not decided here:** a finding for `transient` on an element that is neither a template's
  root nor an instance root; how the GUI offers to change it (with editing, 4b.4).
