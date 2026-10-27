# ADR 0014: Packs: pre-modelled ideas, with optional code

**Status:** accepted (2026-10-17, project owner). Amended by [ADR 0015](0015-kinds-graphs-invariants.md): packs also provide
connection kinds, and `kind` records gain `applies_to`, `includes` and set-valued `refines`.
Amended by [ADR 0017](0017-templates.md): packs contain template contexts (`templates/`) and no protocols (§1).
Amended by [ADR 0020](0020-reading-code.md): pack code reaches the core's Tree-sitter and SCIP
support through `pernocta.packapi` (§7).
**Amends:**
- [ADR 0009](0009-core-is-format-agnostic.md): "plugins" become **packs**, which are data
  first, with optional code
- FOUNDING **P10** and **P11**: technology knowledge and new kinds come from packs
- [ADR 0004](0004-bindings.md): a binding scheme is a domain that declares the `binding`
  capability (normally the pack's ID, as before)
- [ADR 0005](0005-directory-layout.md): `pernocta/packs.lock` and `pernocta/icons/` join the
  layout
- [ADR 0006](0006-engine-language-python.md): pack code is loaded from pack directories, not
  discovered through Python entry points
- [ADR 0001](0001-source-of-truth.md) is kept, not changed: a committed lock file keeps the
  repository authoritative while packs live outside it (§6)

## Context

ADR 0009 moved all technology knowledge out of the core into plugins, and the step 3 plan
made those plugins Python entry points returning contribution objects. Most of what they
would contribute is data: element kinds and their icons, protocols, named types,
type-source files. That data is best written in the same TOML records as a project, so
people and agents can read and write it without Python, and loading it is the same code
path as loading a project.

Some capabilities can't be data: deciding inclusion between JSON Schemas, ordering
PEP 440 versions, reading a type-source file, resolving Python symbols. The core must call
code for these. Splitting code into a separate kind of package was considered and
rejected: in practice code comes either alone with its pack's data or not at all, so the
two belong together.

The word "library" was considered and rejected as too common in software.

## Decision

### 1. A pack is a directory of data, with optional code

```
<id>/<version>/
  pack.toml          # the manifest (§2)
  kinds.toml         # the same record specs and canonical form as a project's model
  protocols.toml
  types.toml
  domains.toml       # §4; packs only
  types/…            # type-source files, referenced as <domain>:@types/…
  icons/*.svg        # §5
  integrations/*.toml  # integration manifests (record-format §9)
  code/…             # §7; only if the manifest has [code]
```

- **A pack may contain** kinds, protocols, named types, domains, type-source files, icons,
  integration manifests and code.
- **A pack may not contain** elements, ports, connections, views or isolations. Pre-modelled
  structure is expressed as protocols. Code scaffolding is out of scope: pernocta gives
  detailed context to whoever writes the code, and doesn't write it.
- **Pack files are loaded by the project's loader**, with the same record specs, errors and
  findings. pernocta never rewrites them.
- `@path` references resolve against the root of whichever pack (or project) owns the
  record.

### 2. The manifest

`pack.toml` holds:
- `format`, the pack format version
- `id`, `version` (semver), `title`, `description`
- `license`, an SPDX expression
- `requires`: other packs, each with a version range (§6)
- `[code] entry = "<module>:<function>"`, only if the pack has code

Whether a pack contains code is **derived** from `[code]`, never declared separately, so
the two can't disagree.

### 3. Namespaces

- **A pack ID is a single snake_case segment.** The pack owns the name `<id>` and every
  name `<id>.*`.
- **Reserved IDs:** the core vocabulary's names (ADR 0013 §6), `custom` (the project) and
  `path` (the core's binding scheme).
- **Nothing overrides anything.** A pack extends another pack's idea by defining its own
  name that `refines` it, never by adding to the other pack's records.
- **The merge doesn't depend on order.** A clash is a finding, never "last one wins" (P2).
- **Code may only implement names its pack's data declares** (§4). The data alone says
  which names a pack takes.
- Without a registry, two authors can pick the same ID. For now that is a finding when both
  are installed.

### 4. Domains declare what code provides

A new record type, `domain`, allowed only in packs:

| Field | Meaning |
|---|---|
| `name` | Registry name, in the pack's namespace (`json`, `python.type`, `pep440`) |
| `description` | |
| `capabilities` | A non-empty set of: `set` (a set algebra over the domain's values, ADR 0008), `version_scheme` (values are versions and ranges, which the core turns into intervals), `type_source` (resolves `<domain>:@<path>#<fragment>`, ADR 0011), `binding` (usable as a scheme in `binds`, with definition listing, existence and containment, ADR 0004) |

One prefix form, `<domain>:`, then covers values (`json:{…}`), versions (`pep440:>=3.12`),
type sources (`json:@types/x.json#/$defs/y`) and bindings (`python:quakelog.cli`).

- A declared capability whose implementation is missing, because the code is absent or
  failed to load, makes the affected values **unknown** (P14), not errors.
- Code that registers an undeclared name, or a capability its domain doesn't declare, is an
  error.
- Future code contributions (exporters, verification hooks on kinds) will each get a
  declaring record in the same way, when they are introduced.

### 5. Kinds gain an icon and attribute meanings

- **`icon`:** a path to an SVG file in the pack. Project kinds may have icons too, in
  `pernocta/icons/` (low priority).
- **`description`.**
- **Attribute declarations:** the attributes a kind gives meaning to, each with a pernocta
  type expression and an optional default. This is where the meaning of `attrs.*` lives.
  The exact syntax is fixed in record-format.

**SVG icons are graphics only.** They are checked against an allowlist, after parsing with
defusedxml, which refuses DTDs and entity expansion:
- allowed: shapes, paths, groups, gradients, clip paths, masks, `title`, `desc`, and `use`
  with internal `#id` references only
- refused: `script`, `foreignObject`, `image`, any `on*` attribute, any `href` not starting
  with `#`, SMIL animation (it can rewrite `href`), `url()` outside the file, `@import`
- a size limit

### 6. Where packs live, and which versions are used

- **One user-global directory:** `<user data dir>/pernocta/packs/<id>/<version>/`, with the
  user data directory from `platformdirs` (`$XDG_DATA_HOME`, default `~/.local/share`, on
  Linux). There is no project-local pack directory and no system-wide one.
  `PERNOCTA_PACKS_DIR` overrides it, and the core takes the directory as a parameter, so
  tests and CI can point elsewhere.
- **Several versions of a pack may be installed side by side.** A version directory whose
  name differs from its manifest's `version` is a finding.
- **The project lists the packs it uses directly** in `pernocta.toml`, each with a range:

  ```toml
  [packs]
  messaging = ">=1.2.0 <2.0.0"
  python = "*"

  [pack.python]   # configuration, validated by the pack
  ```

  Dependencies of those packs are resolved automatically.
- **Ranges** are comparator sets (`=`, `>`, `>=`, `<`, `<=`), space-separated for "and", with
  `||` for "or"; `*` is any version. A range is a set of versions (P14). Pre-releases match
  only a range that names a pre-release itself.
- **Resolution** chooses the newest versions that satisfy every range, using resolvelib
  (the resolver pip uses, P4), so a solvable set is never reported as a conflict.
- **A lock file, `pernocta/packs.lock`, is committed.** For every resolved pack it records
  the version and a content hash. Checks use the locked versions; "newest that fits"
  applies only when the lock is created or refreshed, by an explicit command. So the
  repository, not the machine, decides what the model means (P3, ADR 0001). A locked
  version that isn't installed, or an installed pack whose content no longer matches its
  hash, is a finding.

### 7. Code

- **For now, pack code is pure Python that imports only the standard library and
  pernocta's pack API.** Packs with heavier needs (Tree-sitter grammars, for example) wait
  for a later ADR on dependency handling.
- **It is loaded in-process from the pack's directory**, as the package
  `pernocta_packs.<id>`, so two packs' module names can't collide. One version of a pack is
  active per project.
- **The entry function receives a registrar** and registers implementations for the
  domains and capabilities the pack declares.
- **Code is a trust decision.** Whatever installs a pack must say that it contains code, and
  ask.

### 8. Loading

The registry is assembled in this order: the core vocabulary, then the packs in dependency
order (ties broken by ID), then the project's `kinds.toml`, `protocols.toml` and
`types.toml` as the owner `custom`. The order only affects the order of findings, never
the result. Every name records where it came from (pack, version, file, line), so findings
can point at pack files.

### 9. Findings

Codes are assigned in record-format when they are implemented.

**Resolution:**
- a listed pack isn't installed (everything it would provide becomes unknown)
- no installed version satisfies the ranges; ranges that conflict
- a dependency cycle among packs
- a pack's `format` is newer than this pernocta supports
- the same pack ID and version installed twice, or a version directory not matching its
  manifest
- the lock file is missing or out of date; a locked version isn't installed; an installed
  pack's content doesn't match the lock

**Namespace and integrity:**
- a name outside its pack's namespace; a reserved pack ID
- a pack using a name from a pack it doesn't `require`
- broken references inside a pack, including missing type-source files, fragments or icons
- a `refines` cycle, or `refines` pointing at the wrong category (a kind refining a
  protocol)
- a domain capability without an implementation (info: its values become unknown); code
  registering something its data doesn't declare (error)
- an icon that fails the SVG allowlist

**Use by the project:**
- an unknown name, with a hint when an installed but unlisted pack provides it
- a listed pack that nothing uses (info)
- a deprecated name, with what replaces it
- an attribute the element's kind doesn't declare (info); an attribute value outside its
  declared type (graded)

### 10. pernocta's own use of a technology stays separate from its model of it

pernocta itself uses semver for pack versions, and TOML for its files. A `semver` pack that
models semver for projects is a separate thing, even if its code reuses pernocta's
implementation. ADR 0009's scope clause already covers this. It may need revisiting if
pernocta comes to model itself.

## Consequences

- **The word "plugin" is retired** in favour of "pack" throughout the docs.
- FOUNDING P10 and P11 are restated (below).
- **record-format changes** (made in slice 1 step 3d):
  - the `domain` record
  - new `kind` fields
  - `[packs]` and `[pack.<id>]` in `pernocta.toml`, replacing `[plugins] enabled` and
    `[plugin.<id>]`
  - integration manifests shipped in packs
  - `packs.lock` in the layout (ADR 0005)
- **core-architecture §4:** the entry-point groups are replaced by one pack format and a
  registrar API, and step 3's parts 3d–3h are re-planned.
- **New runtime dependencies:** platformdirs, resolvelib, defusedxml.
- **The example project lists the packs it would use** (python, json, semver, pep440, and
  topic packs for its element kinds). Until those exist, its test expects the "pack not
  installed" findings and no errors. The core's own tests use a test pack from a fixture
  directory.

**Deferred:**
- how packs are installed and distributed (from a path, git or a registry)
- dependency handling for pack code
- declaring exporters and verification hooks on kinds
- arbitrating pack IDs between authors

**P10 text, as amended in FOUNDING:**

> **P10. Language-, format- and protocol-agnostic core.** The core has no built-in
> knowledge of any programming language, data format, protocol, type-source format or
> version scheme. All of them come from packs: language packs map code onto
> language-neutral element kinds; protocol and type-source packs describe how elements
> connect; cross-language connections are modelled explicitly through boundary artifacts
> (API schemas, protobuf, SQL schemas, queue topics, FFI declarations), which are
> first-class type sources: the types that connections carry are defined in them.

**P11 text, as amended in FOUNDING:**

> **P11. Structure kinds are extensible.** A structure kind is defined by an
> **interface**, a **verification method**, and optionally a **binding to an external
> tool**. New kinds (optimisable slots, delegated services, model calls, invariants,
> migrations, …) are added in packs without changing the core: their definitions are data,
> and any verification that data can't express is the pack's code.
