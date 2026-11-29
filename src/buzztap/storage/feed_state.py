"""The `feed_state` table; implements the collector's `FeedStateStore` interface."""

from datetime import datetime

from buzztap.common.clock import from_iso, to_iso
from buzztap.domain.news import FeedState
from buzztap.storage.database import Database


class SqliteFeedStateStore:
    """Remembers cache headers, fetch times and backoff per feed."""

    def __init__(self, database: Database) -> None:
        """Use an already migrated database."""
        self._db = database

    def get(self, source_id: str) -> FeedState:
        """Return the stored state, or an empty one for a new feed."""
        row = self._db.conn.execute(
            "SELECT * FROM feed_state WHERE source_id = ?", (source_id,)
        ).fetchone()
        if row is None:
            return FeedState(source_id)
        return FeedState(
            source_id=source_id,
            etag=row["etag"],
            last_modified=row["last_modified"],
            last_fetched_at=_read(row["last_fetched_at"]),
            failures=row["failures"],
            backoff_until=_read(row["backoff_until"]),
        )

    def save(self, state: FeedState) -> None:
        """Insert or replace a feed's state."""
        self._db.conn.execute(
            "INSERT OR REPLACE INTO feed_state(source_id, etag, last_modified, last_fetched_at, "
            "failures, backoff_until) VALUES (?, ?, ?, ?, ?, ?)",
            (
                state.source_id,
                state.etag,
                state.last_modified,
                _write(state.last_fetched_at),
                state.failures,
                _write(state.backoff_until),
            ),
        )


def _read(value: str | None) -> datetime | None:
    return from_iso(value) if value else None


def _write(value: datetime | None) -> str | None:
    return to_iso(value) if value else None
