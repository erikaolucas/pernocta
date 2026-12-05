# TODO

Things the project owner wants to come back to, without a date. Each one becomes an ADR, a
friction-log entry or a plan step when it is taken up.

- **Revisit the command line's syntax** (2026-11-17). After `status` and `diff` (ADR 0034,
  step 5): commands, arguments, options and their names, taken as a whole.
- **Tests as their own construct** (2026-11-17). Tests are a poor fit for elements; a new
  construct will exist, of which tests are instances. To decide with ADR 0032.
- **Markdown output for `diff`** (2026-11-17). Skipped in step 5 for now: ADR 0029 §3's
  tables, for pull request comments.
- **Review the remaining hand-lifted `requires` connections** (2026-11-17). ADR 0034 §6
  says the connections lifted by hand on 2026-11-13 are removed once imports are
  extracted. Those from the operations slices into the core are gone, replaced by one
  connection between the layers. The rest, inside the core, to the packs, from the
  interfaces and to `pernocta.text`, wait for a review by hand: keep what is intent, remove
  what only copies an import.
- **Configurable defaults and gradings, then custom metrics** (2026-12-04). Defaults and
  graded findings are more convivial when a project can change them. One way to start:
  mark every default in the code with one kernel function, `default(name, value)`, which
  returns its value today and reads the project's configuration later, so no call site
  moves; and a test, like `tests/kernel/test_finding_codes.py`, that every name is
  documented. The count of marks is the measurement (ADR 0031). For findings, a project
  would turn a code off or clamp its severity, per path, as ruff and SARIF do, rather than
  reprogram its grading. A tool for custom metrics comes after.
- **Several `pernocta/` directories, one model** (2026-12-04). A `pernocta/` need not sit
  at the repository's root. Where there are several, perhaps nested, they are read as one
  model, record by record, and each change is written to the directory that should hold
  it. To settle: which directory a new record goes to; containment across directories;
  one lock file or several; and whether each directory can be removed alone without
  breaking the others.
