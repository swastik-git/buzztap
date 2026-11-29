-- Per-feed memory for conditional requests, refresh intervals and backoff (Phase 1).

CREATE TABLE feed_state (
    source_id       TEXT PRIMARY KEY,
    etag            TEXT NOT NULL DEFAULT '',
    last_modified   TEXT NOT NULL DEFAULT '',
    last_fetched_at TEXT,
    failures        INTEGER NOT NULL DEFAULT 0,
    backoff_until   TEXT
);
