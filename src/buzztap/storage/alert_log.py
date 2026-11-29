"""When each alert key was last sent."""

from datetime import datetime, timedelta

from buzztap.common.clock import to_iso
from buzztap.storage.database import Database


class SqliteAlertLog:
    """`alert_log` table; implements the Ops `AlertStore` interface."""

    def __init__(self, database: Database) -> None:
        """Use an already migrated database."""
        self._db = database

    def claim(self, key: str, now: datetime, interval: timedelta) -> tuple[bool, str | None]:
        """Atomically claim the right to send an alert.

        Args:
            key: Alert identity.
            now: Current time.
            interval: Minimum gap between two sends of one key.

        Returns:
            Whether the claim succeeded, and the previous timestamp for `release`.

        Side effects:
            Writes `now` for the key when the claim succeeds.
        """
        row = self._db.conn.execute(
            "SELECT last_sent_at FROM alert_log WHERE key = ?", (key,)
        ).fetchone()
        previous = None if row is None else str(row["last_sent_at"])
        cursor = self._db.conn.execute(
            "INSERT INTO alert_log(key, last_sent_at) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET last_sent_at = excluded.last_sent_at "
            "WHERE alert_log.last_sent_at <= ?",
            (key, to_iso(now), to_iso(now - interval)),
        )
        return cursor.rowcount == 1, previous

    def release(self, key: str, previous: str | None) -> None:
        """Undo a claim after a failed send."""
        if previous is None:
            self._db.conn.execute("DELETE FROM alert_log WHERE key = ?", (key,))
            return
        self._db.conn.execute(
            "UPDATE alert_log SET last_sent_at = ? WHERE key = ?", (previous, key)
        )
