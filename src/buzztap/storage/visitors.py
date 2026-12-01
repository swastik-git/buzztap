"""Visitors of the News bot; implements the `VisitorStore` interface."""

from buzztap.common.clock import Clock, to_iso, utc_now
from buzztap.domain.control import Visitor
from buzztap.storage.database import Database


class SqliteVisitorStore:
    """One row per person, with whether the owner has been told."""

    def __init__(self, database: Database, clock: Clock = utc_now) -> None:
        """Use an already migrated database."""
        self._db = database
        self._clock = clock

    def needs_notice(self, visitor: Visitor) -> bool:
        """Remember the person; True while the owner has not been told about them."""
        self._db.conn.execute(
            "INSERT OR IGNORE INTO visitors(user_id, name, username, first_seen_at) "
            "VALUES (?, ?, ?, ?)",
            (visitor.user_id, visitor.name, visitor.username, to_iso(self._clock())),
        )
        row = self._db.conn.execute(
            "SELECT notified_at FROM visitors WHERE user_id = ?", (visitor.user_id,)
        ).fetchone()
        return row["notified_at"] is None

    def mark_notified(self, user_id: int) -> None:
        """The owner has been told."""
        self._db.conn.execute(
            "UPDATE visitors SET notified_at = ? WHERE user_id = ?",
            (to_iso(self._clock()), user_id),
        )

    def total(self) -> int:
        """How many different people have messaged the bot."""
        return int(self._db.conn.execute("SELECT COUNT(*) FROM visitors").fetchone()[0])
