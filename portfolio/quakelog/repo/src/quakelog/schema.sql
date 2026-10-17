-- quakelog database schema (contract for the `sql` port of the Database element).

CREATE TABLE IF NOT EXISTS events (
    id          TEXT    PRIMARY KEY,           -- USGS event id, e.g. nc75448966
    time_ms     INTEGER NOT NULL,              -- epoch milliseconds
    updated_ms  INTEGER NOT NULL,              -- upstream `updated`; newer replaces older (req. 2)
    longitude   REAL    NOT NULL,
    latitude    REAL    NOT NULL,
    depth_km    REAL    NOT NULL,              -- can be negative
    mag         REAL,                          -- NULL means missing, never 0 (req. 6)
    mag_type    TEXT,
    place       TEXT,
    event_type  TEXT    NOT NULL,              -- open set, stored verbatim (req. 7)
    status      TEXT    NOT NULL CHECK (status IN ('automatic', 'reviewed', 'deleted')),
    felt        INTEGER,
    cdi         REAL,
    mmi         REAL,
    alert       TEXT    CHECK (alert IN ('green', 'yellow', 'orange', 'red')),
    tsunami     INTEGER NOT NULL CHECK (tsunami IN (0, 1)),
    net         TEXT    NOT NULL,
    url         TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS events_time ON events (time_ms);

CREATE TABLE IF NOT EXISTS runs (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at      TEXT    NOT NULL,          -- ISO-8601 UTC
    finished_at     TEXT,
    window_start    TEXT    NOT NULL,
    window_end      TEXT    NOT NULL,
    min_magnitude   REAL,
    queries         INTEGER NOT NULL DEFAULT 0,
    received        INTEGER NOT NULL DEFAULT 0,
    inserted        INTEGER NOT NULL DEFAULT 0,
    updated         INTEGER NOT NULL DEFAULT 0,
    unchanged       INTEGER NOT NULL DEFAULT 0,
    rejected        INTEGER NOT NULL DEFAULT 0,
    outcome         TEXT    NOT NULL DEFAULT 'running'
                    CHECK (outcome IN ('running', 'ok', 'failed')),
    error           TEXT
);
