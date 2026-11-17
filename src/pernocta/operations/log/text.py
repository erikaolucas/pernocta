"""`log` as text: each commit on a line, with what it changed below it."""

from __future__ import annotations

from pernocta.operations.log.work import LogResult, RecordEntry

SHOWN = 10  # records listed under a commit; the JSON has them all


def log_lines(result: LogResult) -> list[str]:
    lines: list[str] = []
    if result.ref is not None:
        lines += [f"log of {result.ref.summary()}", ""]
    if not result.entries:
        return [*lines, "no commits changed it" if result.ref else "no commits changed records"]
    for entry in result.entries:
        c = entry.commit
        lines.append(f"{c.sha[:12]} {c.date[:10]} {c.author}: {c.subject}")
        if result.ref is not None:
            lines += [
                f"  {r.change}: {', '.join(r.fields)}" if r.fields else f"  {r.change}"
                for r in entry.records
            ]
        else:
            lines += [f"  {_record(r)}" for r in entry.records[:SHOWN]]
            if len(entry.records) > SHOWN:
                lines.append(f"  and {len(entry.records) - SHOWN} more records")
        lines += [f"  code {path}" for path in entry.code]
    if result.more:
        lines.append("older commits left out: --limit for more")
    return lines


def _record(r: RecordEntry) -> str:
    where = "" if r.context == "model" else f"{r.context}:"
    name = f"{r.path} ({r.key})" if r.path else f"{where}{r.key}"
    fields = f": {', '.join(r.fields)}" if r.fields else ""
    return f"{r.change:<8} {r.record_type} {name}{fields}"
