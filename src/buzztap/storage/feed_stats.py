"""The `feed_stats` table; implements the collector's `FeedStatsStore` interface."""

from buzztap.domain.news import FeedStats
from buzztap.storage.database import Database

_COUNTS = ("fetched", "new_after_dedupe", "blocked", "shortlisted", "approved", "errors")


class SqliteFeedStatsStore:
    """Daily counts per feed, used by `feeds-report` and the fortnightly review."""

    def __init__(self, database: Database) -> None:
        """Use an already migrated database."""
        self._db = database

    def add(self, day: str, stats: FeedStats) -> None:
        """Add one fetch's counts to a day's totals."""
        self._db.conn.execute(
            "INSERT INTO feed_stats(day, query_id, fetched, new_after_dedupe, blocked, "
            "shortlisted, approved, errors, last_http) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(day, query_id) DO UPDATE SET fetched = fetched + excluded.fetched, "
            "new_after_dedupe = new_after_dedupe + excluded.new_after_dedupe, "
            "blocked = blocked + excluded.blocked, "
            "shortlisted = shortlisted + excluded.shortlisted, "
            "approved = approved + excluded.approved, errors = errors + excluded.errors, "
            "last_http = excluded.last_http",
            (
                day,
                stats.query_id,
                *(getattr(stats, name) for name in _COUNTS),
                stats.last_http,
            ),
        )

    def report(self, since_day: str) -> list[FeedStats]:
        """Total per feed from `since_day` (YYYY-MM-DD) on, with the latest HTTP result."""
        rows = self._db.conn.execute(
            "SELECT query_id, SUM(fetched), SUM(new_after_dedupe), SUM(blocked), "
            "SUM(shortlisted), SUM(approved), SUM(errors), "
            "(SELECT last_http FROM feed_stats AS latest WHERE latest.query_id = s.query_id "
            "ORDER BY day DESC LIMIT 1) "
            "FROM feed_stats AS s WHERE day >= ? GROUP BY query_id ORDER BY query_id",
            (since_day,),
        )
        return [
            FeedStats(
                query_id=row[0],
                **{name: row[position] for position, name in enumerate(_COUNTS, start=1)},
                last_http=row[len(_COUNTS) + 1] or "",
            )
            for row in rows
        ]
