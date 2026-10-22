# ADR 0005: Directory layout

**Status:** accepted (2026-10-13, project owner). Amended by [ADR 0014](0014-packs.md):
`pernocta.toml` lists packs rather than enabled plugins, `pernocta/packs.lock` pins them,
and project kinds' icons live in `pernocta/icons/`. Amended by [ADR 0017](0017-templates.md): the project's templates
live in `pernocta/templates/`, and `model/protocols.toml` is removed.

## Decision

A project keeps everything pernocta owns in one visible directory at the repository root:

```
<repo>/
  pernocta/
    pernocta.toml               # project config: root, enabled plugins, integrations
    .gitignore                  # written by pernocta; contains ".cache/"
    requirements/
      R-XXXXXXXX-slug.md
    model/
      elements.toml             # or elements/*.toml once sharded (ADR 0002)
      ports.toml
      connections.toml
      protocols.toml            # project-local protocol definitions
      kinds.toml                # project-local kinds and building blocks
      views.toml
      types.toml                # project-local named types
    types/                      # type sources pernocta writes (added by ADR 0011)
    .cache/                     # git-ignored: index.db (working store), change journal, plugin caches
```

1. **The directory is visible** (`pernocta/`, not `.pernocta/`). It holds documentation a
   reader should find (P13).
2. **pernocta ignores its own cache with a `.gitignore` inside `pernocta/`**, so
   adopting pernocta doesn't require editing the repository's root `.gitignore` (P5:
   non-invasive).
3. **Paths in bindings are relative to the project root**: the directory containing
   `pernocta/`, unless `root` in `pernocta.toml` says otherwise.
4. **Generated exports** (Mermaid and others) are written to a configurable location,
   by default `pernocta/exports/`. Whether to commit them is the project's choice.
5. **One `pernocta/` per repository** for now. Nested projects in monorepos are a later
   decision.

## Consequences

- `pernocta init` creates this tree, and `pernocta doctor` checks it.
- Removing pernocta from a project means deleting `pernocta/`, plus any integration files
  it installed elsewhere, each of which is removed through its own remove step (P5).
