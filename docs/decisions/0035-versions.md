# ADR 0035: Three versions, all semver, read exactly

**Status:** accepted (2026-11-17, project owner).
**Amends:** record-format §10 (draft revisions without changing `format`, and
`pernocta migrate`), C2's header (record-format §5), api.md §1 (`"api": 0`), pack-api.md
§1 (`api = 1`), cli.md §6 (`pernocta migrate`).
**Asked for by:** the project owner, 2026-11-17, while planning ADR 0034's step 5: a diff
reads files at older git revisions, and has to know which of them it can read.

## Context

pernocta has three interfaces that others build on, each with a version of its own:

| Interface | Version today | Where |
|---|---|---|
| The file format (record-format.md) | `format = 1` | `pernocta.toml`, `packs.lock` and `pack.toml`, as an integer; model, template and pack data files only in a comment header, which C2 checks as part of the canonical form; requirement files nowhere |
| The core API (api.md) | `"api": 0` | every result |
| The pack API (pack-api.md) | `[code] api = 1` | `pack.toml` of a pack with code |

Until format 1 is released, record-format §10 lets its draft revisions change fields
without changing `format`. Seventeen revisions have done so. No file says which revision
it was written in, so older files are recognised only case by case:

- fields earlier revisions had (`parents`, `root`, `transient`, a view's `boxes` and
  `instances`), refused at load, naming the revision;
- record files earlier revisions had (`protocols`);
- template files directly in `templates/`, rather than in a template's directory.

What was added or changed in meaning is not recognised at all. A file of revision 14
loads under revision 15 and lacks only descriptions. A file of revision 16 loads under
revision 17, and its `no_path` invariants now mean something else, since a path from a
member back to itself no longer counts. Nothing says so.

Step 5 makes this worse. `diff`, `status` and `log` read the model at git revisions, and
most of this repository's history is in revisions older than 17. Each case would be
loaded as if it were current.

## Decision

### 1. Three versions, each semver

| Version | Now | Written in | Read by |
|---|---|---|---|
| **Format** | `0.17.0` | every file in pernocta's format (§2) | the core, at load |
| **Core API** | `0.1.0` | every result: `"api": "0.1.0"` | frontends, scripts, MCP clients |
| **Pack API** | `0.0.0` | `pack.toml`: `[code] api = "0.0.0"` | the core, when it loads a pack's code |

Each is a [semver 2.0.0](https://semver.org) version, held as a string. They are
independent of one another and of pernocta's own package version: a given pernocta reads
one format version and implements one version of each API.

The format's draft revision 17 is `0.17.0`. Earlier revisions are named the same way in
the spec's history (revision 13 is `0.13.0`), though no file carries those versions.

### 2. Every file says its format version

- **TOML files** have a top-level `format = "0.17.0"`: on the first line after the header
  and its blank line, before any table. This covers `pernocta.toml`, `packs.lock`, model
  files, project and pack template files, pack data files (kinds, types, domains) and
  `pack.toml`.
- **Requirement files** have `format: 0.17.0` as the first key of their front matter.
  `pernocta req new` writes it.
- **The comment headers no longer name a version:** `# Format:
  docs/spec/record-format.md.` The key is the version, and a comment is only for readers.
- **Files in other formats are not versioned by pernocta:** icons (SVG), code, and the
  `.gitignore` that `init` writes.
- Integration manifests, when the core reads them, carry the key too.

### 3. Read exactly, with no compatibility

Until compatibility between versions is decided, in an ADR of its own:

- **A reader accepts exactly its own version.** A file with no version, or any other
  version, older or newer, is not read. The message names the file, its version (or its
  lack of one) and the version this pernocta reads.
- **What "not read" means is what it means today for each file.** A project file
  (`pernocta.toml`, `packs.lock`, a model, template or requirement file) makes the project
  unloadable, as other load errors do. A pack file makes that pack unusable (K7, error
  severity), and what the pack provides is *unknown*, as for any pack that fails to load.
  A pack whose `[code] api` differs is not loaded (K12).
- **Every change raises the minor version, and the patch stays 0.** Semver puts
  incompatible changes in the minor version below 1.0.0. Since every version is read
  exactly, every change is incompatible, and patch versions would mean nothing until
  compatibility rules exist.
- **No `pernocta migrate` before 1.0.0.** A change that needs files rewritten comes with
  a script in `tools/`, as `tools/migrate_r13.py` did, run over this repository's files.
  Projects elsewhere are rewritten by hand or by that script.

### 4. What raises each version

- **Format:** any change to what a file may contain or what it means: a field, a record
  type, a file's name or layout, the canonical form (record-format §5), the core
  vocabulary, or the meaning of a value. Revision 17 would have raised it, though no field
  changed. New findings don't, since they are what pernocta concludes from files, not what
  the files are.
- **Pack API:** any change to what pack code calls or implements (pack-api.md).
- **Core API:** a change that removes or renames a key, or changes a value's meaning, in
  any operation's parameters or results, as api.md §1 says now. Unlike the other two, it
  is raised **when a release is published**, by comparing the release's result schema
  with the last published one (ADR 0034, step 4, on not committing the API schema). Nothing
  reads it to refuse anything, and slices add and remove operations without touching a
  version, as ADR 0034 §3's rule 3 needs. Until the first publication it is `0.1.0`.

### 5. Old special cases go

The rules that recognise earlier revisions are removed: the retired fields
(`store/codecs.py`), the retired record files (`store/specs.py`) and flat template files
(`store/templates.py`). A file written before 0.17.0 has no version, which says all they
said, and covers what they missed.

## Consequences

- **record-format.md:**
  - its title and status name format `0.17.0`;
  - the revision list becomes the version history;
  - §10 is rewritten to §1–§4 above;
  - C2's header loses the version, and a rule for the `format` key's place joins C2;
  - §7.1 gains `format` in the front matter;
  - the JSON Schemas move from `docs/spec/schemas/v1/` to `docs/spec/schemas/`, their
    `$id`s naming the version, so a version change doesn't move every schema.
- **api.md** §1 and every result: `"api": "0.1.0"`. **pack-api.md:** `api = "0.0.0"`, and
  its title. **cli.md** §6: `migrate` waits for 1.0.0.
- **The code:** the format version is one constant in the store, replacing `FORMAT` in
  `config.py`, `manifest.py` and `registry/lock.py` and the version in the headers. The
  pack API's `API_VERSIONS` becomes one version.
- **This repository's files** are rewritten once, by `tools/migrate_0_17.py`: `pernocta/`,
  `portfolio/`, `docs/spec/examples/`, `packs/`, and the fixtures and test packs under
  `tests/`. Packs whose files change are installed again, and the projects that use them
  locked again, since a lock pins a pack's content.
- **Older git revisions can't be read.** For step 5, a revision before this change is a
  state that doesn't load, and `diff`, `status` and `show <ref>@<rev>` report it as one.
  `log`, which compares records as TOML tables at each commit, reads them anyway.
- **Every format change now touches every file**, through the migration script, and the
  diff that adds a field also rewrites one line in every file. That is the cost of exact
  reading, accepted while the format changes often and has one user.
- **Measured by** (ADR 0031):
  - the friction-log entries where a file wasn't read for its version, and whether the
    message said what to do;
  - the format versions raised between now and 1.0.0, and how many needed a migration
    script that did more than change the version;
  - the lines of revision-specific load rules removed (§5), against the version check
    that replaces them.

## Added on implementation

**2026-11-17:**

- **0.17.0 is revision 17 with the `format` keys.** Adding the key is itself a change to
  every file, so by §4 it would raise the version. It doesn't: revision 17's files have no
  version, so they are not read either way, and 0.17.0 is the first version any file says.
- **One module holds the format version,** `pernocta.format_version`: the version, the
  TOML line, and the message for a file that isn't read. The store, the lock, the
  requirements and `pack.toml` all use it, in place of three `FORMAT` constants. It is
  bound to `pernocta.core.store`.
- **A file of another version is not read further:** only the version problem is reported,
  not the file's other problems, which belong to a format this pernocta doesn't know.
- **`[plugins]` in `pernocta.toml` went too,** with the three rules §5 names: it recognised
  files from before ADR 0014, which have no version.
- **An integer `[code] api`, as every pack had, fails `pack.toml`'s field check,** so the
  pack is K7 (its manifest can't be read), not K12. A semver string other than `"0.0.0"`
  is K12, as §3 says.
- **Tests write files with `PREAMBLE`** (`tests/support`): the header, a blank line and the
  format line. The two new lines moved every expected line number in model, template and
  pack data files by two, and in requirement files by one.
- **`tools/migrate_0_17.py` rewrote 65 files:** `pernocta/`, the spec's example, `packs/`
  and `tests/packs/`. `portfolio/mtbf/extracted/` is a phase-1 sketch that nothing loads,
  and was left alone. The Python pack was installed again (`pack install --force`) and
  `pernocta/packs.lock` locked again, its hash changed with the pack's files.
- **An MCP server started before the change can't read the migrated files** until it is
  restarted: it reports `pernocta.toml` as unloadable.
