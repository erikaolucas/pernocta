# ADR 0002: Structure format: pernocta's own canonical TOML records

**Status:** accepted (2026-10-13, project owner)
Amended by [ADR 0027](0027-exported-diagrams-gui-paused.md): LikeC4 and Mermaid are export formats (§1's "no exporter" no longer holds).
**Supersedes:** the LikeC4-based format explored in Phase 1
([structure-format.md](../spec/structure-format.md) §11 and its LikeC4 example workspace).
**Amends:** FOUNDING P4 (LikeC4 removed from the list of adopted tools).

## Context

Phase 1 leaned towards LikeC4 as the structure format. The hand model of mtbf and the
format discussion that followed showed four problems:

- **Metadata holds only flat strings**, so typed data, sets and intervals
  ([ADR 0008](0008-declarations-denote-sets.md)) have to be squeezed into string fields.
- **Elements are identified by their position in the tree.** Regrouping mtbf into two
  subsystems rewrote 149 references.
- **The parser and language services are TypeScript**, but the core is Python
  ([ADR 0006](0006-engine-language-python.md)).
- **The files are tool-written anyway** ([ADR 0010](0010-tool-written-model-files.md)), so
  LikeC4's hand-editing ergonomics bring nothing.

Its viewer is not a sufficient base for the GUI ([ADR 0007](0007-browser-first-frontend.md)),
and pernocta needs its own MCP server regardless (P6).

A merge simulation (300 records; two branches; 200 trials per scenario; `git merge-file`)
compared serialisations:

| Format | Both add 3 elements | Edit different elements | Edit different fields of one element | One adds, one edits |
|---|---|---|---|---|
| TOML blocks, sorted by ID | 7% | 0% | 0% | 0% |
| JSON Lines, sorted by ID | 6.5% | 0.5% | 100% | 1.5% |
| JSON array (pretty), sorted by ID | 8% | 0% | 0% | 0% |
| TOML blocks, appended at the end | 100% | 0% | 0% | 0% |

## Decision

1. **pernocta defines its own structure format.** LikeC4 is dropped: no source format, no
   exporter. Diagrams come from pernocta's browser GUI and its Mermaid exporter.
2. **Flat records, referenced by ID.**
   - Elements, ports, connections, protocols, kinds and views are separate records.
   - Hierarchy is a `parent` field; a port names its `element`; a connection names its
     two ports.
   - Regrouping changes one field, and records never move between files.
3. **One file per record type**: `elements.toml`, `ports.toml`, `connections.toml`,
   `protocols.toml`, `kinds.toml`, `views.toml`. The loader also accepts several shards per
   type (`elements/*.toml`), so splitting a file that grows large later is not a format
   change.
4. **TOML, in one canonical form.** The writer always produces exactly the same bytes for
   the same model:
   - records are arrays of tables (`[[element]]`), **sorted by ID**, with one blank line
     between records
   - fields appear in schema order, one per line; absent fields are omitted (absent
     means ⊤, ADR 0008)
   - set-valued fields (for example `binds`) are written sorted
   - intervals are inline tables (`{ must = …, may = … }`)
   - UTF-8, LF line endings, a final newline, no comments
   - reading uses `tomllib` (standard library); writing uses pernocta's own canonical
     emitter
5. **JSON Schemas define each record type** and validate the parsed data, whatever the
   file syntax. They are generated from the core's data model, so they cannot drift from
   it.
6. **A record-level git merge driver** ships as an integration (P5), registered through
   `.gitattributes`. It resolves independent additions (the remaining ~7%) and reports
   real conflicts in model terms ("both branches changed the protocol of port E-T2Q9").
   Plain git merges keep working without it.
7. **Views are committed records** in `views.toml`: what each view includes, its filters,
   and any manual node positions. Automatic layout is derived.

Directory layout, as decided in [ADR 0005](0005-directory-layout.md):

```
pernocta/
  pernocta.toml
  requirements/R-XXXX-slug.md
  model/
    elements.toml  ports.toml  connections.toml
    protocols.toml kinds.toml  views.toml
  .cache/                       # git-ignored: index.db, journal
```

## Consequences

- FOUNDING P4's list of adopted standards loses LikeC4. Mermaid stays, as the plain-text
  diagram format GitHub and GitLab render without tools (supports P13).
- **[structure-format.md](../spec/structure-format.md)**: its abstract model stays
  (elements, ports, protocols, relation kinds, graphs, constraints). Its LikeC4 concrete
  syntax (§11) and the LikeC4 example workspace are superseded. A TOML record
  specification replaces them.
- **The mtbf extracted model** (LikeC4) stays as a historical artifact of Phase 1. It is
  not a fixture for the core.
- **ADR 0007** (proposed) loses LikeC4 as its layout and rendering source. The layout
  engine becomes an open question there.
- **The Phase 2 writer** is a canonical emitter, not a format-preserving editor of
  hand-written files. Phase 2's "format-preserving writer" requirement still applies to
  requirement Markdown, which people edit by hand.
