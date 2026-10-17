# quakelog

Keeps a local SQLite copy of earthquake events from the
[USGS FDSN Event Web Service](https://earthquake.usgs.gov/fdsnws/event/1/).

Status: **scaffold**. `init` works; `fetch` and `runs` are not implemented yet. See
[../PLAN.md](../PLAN.md) for the requirements and milestones.

```sh
uv sync
uv run quakelog --db quakes.sqlite3 init
uv run quakelog --db quakes.sqlite3 fetch --start 2026-10-01 --end 2026-10-08 --min-mag 2.5
uv run pytest
```

## Layout

| Module | Role |
|---|---|
| `cli.py` | The operator's interface; argument parsing only |
| `sync.py` | One fetch run end to end: fetcher → decoder → store |
| `fetcher.py` | HTTP to USGS: queries, window splitting, response classification |
| `decoder.py` | Narrows raw GeoJSON features into exact `Event` records; rejects, never coerces |
| `store.py` + `schema.sql` | The only SQL: upserts and the run log, one transaction per run |

`tests/fixtures/` holds real responses recorded on 2026-10-13, trimmed to a few events
each while keeping every variant seen (integral magnitudes, negative depths, null fields,
non-earthquake event types, deleted events, the empty and error responses).
`metadata.count` in the trimmed files matches the trimmed feature list. Tests never use
the network.
