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
