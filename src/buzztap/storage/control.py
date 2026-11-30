"""Owner controls and statistics; implements the `ControlStore` interface."""

from datetime import datetime

from buzztap.common.clock import to_iso
from buzztap.domain.control import Controls, PeriodStats
from buzztap.domain.news import NewsStatus
from buzztap.storage.database import Database

PAUSED_KEY = "paused"
QUIET_KEY = "quiet_off"
LAST_DIGEST_KEY = "last_digest_at"
_ON = "1"


class SqliteControlStore:
    """Key-value switches and counts for the bot."""

    def __init__(self, database: Database) -> None:
        """Use an already migrated database."""
        self._db = database

    def controls(self) -> Controls:
        """Current switches."""
        return Controls(
            paused=self._db.kv_get(PAUSED_KEY) == _ON,
            respect_quiet_hours=self._db.kv_get(QUIET_KEY) != _ON,
        )

    def set_paused(self, paused: bool) -> None:
        """Stop or resume digests."""
        self._db.kv_set(PAUSED_KEY, _ON if paused else "0")

    def set_respect_quiet_hours(self, respect: bool) -> None:
        """Keep or ignore quiet hours."""
        self._db.kv_set(QUIET_KEY, "0" if respect else _ON)

    def last_digest_at(self) -> str:
        """When the last digest was sent (UTC text), or empty."""
        return self._db.kv_get(LAST_DIGEST_KEY) or ""

    def set_last_digest_at(self, moment: datetime) -> None:
        """Remember when the last digest was sent."""
        self._db.kv_set(LAST_DIGEST_KEY, to_iso(moment))

    def status_counts(self) -> dict[str, int]:
        """Stories per status."""
        rows = self._db.conn.execute("SELECT status, COUNT(*) FROM news GROUP BY status")
        return {str(row[0]): int(row[1]) for row in rows}

    def llm_requests(self, day: str) -> int:
        """AI requests on a UTC day."""
        row = self._db.conn.execute(
            "SELECT COALESCE(SUM(requests), 0) FROM llm_usage WHERE day = ?", (day,)
        ).fetchone()
        return int(row[0])

    def stats(self, since: datetime) -> PeriodStats:
        """Counts since a time."""
        start = to_iso(since)

        def count(sql: str, *values: object) -> int:
            return int(self._db.conn.execute(sql, values).fetchone()[0])

        return PeriodStats(
            collected=count("SELECT COUNT(*) FROM news WHERE first_seen_at >= ?", start),
            evaluated=count(
                "SELECT COUNT(*) FROM news WHERE first_seen_at >= ? AND final_score IS NOT NULL",
                start,
            ),
            shortlisted=count(
                "SELECT COUNT(DISTINCT i.news_id) FROM digest_items AS i "
                "JOIN digests AS d ON d.id = i.digest_id WHERE d.sent_at >= ?",
                start,
            ),
            rejected=count(
                "SELECT COUNT(*) FROM news WHERE status = ? AND status_changed_at >= ?",
                NewsStatus.REJECTED,
                start,
            ),
            digests=count("SELECT COUNT(*) FROM digests WHERE sent_at >= ?", start),
            liked=count("SELECT COUNT(*) FROM votes WHERE vote = 1 AND voted_at >= ?", start),
            disliked=count("SELECT COUNT(*) FROM votes WHERE vote = -1 AND voted_at >= ?", start),
        )
