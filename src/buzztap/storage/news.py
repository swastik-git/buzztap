"""The `news` table; implements the collector's `NewsStore` interface."""

import json
from dataclasses import asdict
from datetime import datetime

from buzztap.common.clock import from_iso, to_iso
from buzztap.domain.news import FINAL_STATUSES, NewsRecord, NewsStatus, RecentItem
from buzztap.storage.database import Database

# Record fields whose column name differs or whose value needs converting.
_RENAMED = {"published_at": "pub_at"}
_JSON_FIELDS = ("flags", "matched_keywords", "news_items")


class SqliteNewsStore:
    """Reads and writes news items."""

    def __init__(self, database: Database) -> None:
        """Use an already migrated database."""
        self._db = database

    def exists(self, dedupe_key: str) -> bool:
        """Tell whether an item with this key is stored."""
        row = self._db.conn.execute("SELECT 1 FROM news WHERE dedupe_key = ?", (dedupe_key,))
        return row.fetchone() is not None

    def add(self, record: NewsRecord) -> int | None:
        """Insert an item.

        Returns:
            The new row id, or None if the key already exists.
        """
        values = _to_columns(record)
        columns = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        # Column names come from the dataclass, never from input.
        sql = f"INSERT OR IGNORE INTO news({columns}) VALUES ({marks})"  # noqa: S608
        cursor = self._db.conn.execute(sql, tuple(values.values()))
        return cursor.lastrowid if cursor.rowcount == 1 else None

    def mark_india(self, dedupe_key: str) -> None:
        """Tag a stored item `india_angle` (a trend also seen in India)."""
        self._db.conn.execute("UPDATE news SET india_angle = 1 WHERE dedupe_key = ?", (dedupe_key,))

    def recent(self, since: datetime) -> list[RecentItem]:
        """Return items first seen at or after `since`, oldest first, except blocked ones."""
        rows = self._db.conn.execute(
            "SELECT id, title, status, first_seen_at, source_domain, query_id, approx_traffic "
            "FROM news WHERE first_seen_at >= ? AND status != ? ORDER BY first_seen_at, id",
            (to_iso(since), NewsStatus.SKIPPED_RISK),
        )
        return [
            RecentItem(
                id=row["id"],
                title=row["title"],
                status=NewsStatus(row["status"]),
                first_seen_at=from_iso(row["first_seen_at"]),
                source_domain=row["source_domain"] or "",
                query_id=row["query_id"] or "",
                approx_traffic=row["approx_traffic"],
            )
            for row in rows
        ]

    def set_momentum(self, news_id: int, momentum: int) -> None:
        """Update an item's momentum as more sources cover it."""
        self._db.conn.execute("UPDATE news SET momentum = ? WHERE id = ?", (momentum, news_id))

    def expire(self, cutoff: datetime, now: datetime) -> int:
        """Expire unfinished items first seen at or before `cutoff`.

        Returns:
            How many items were expired.
        """
        marks = ", ".join("?" for _ in FINAL_STATUSES)
        sql = (
            "UPDATE news SET status = ?, status_changed_at = ? "  # noqa: S608 - only '?' marks
            f"WHERE first_seen_at <= ? AND status NOT IN ({marks})"
        )
        values = (NewsStatus.EXPIRED, to_iso(now), to_iso(cutoff), *FINAL_STATUSES)
        return self._db.conn.execute(sql, values).rowcount


def _to_columns(record: NewsRecord) -> dict[str, object]:
    values: dict[str, object] = {}
    for name, value in asdict(record).items():
        column = _RENAMED.get(name, name)
        if name in _JSON_FIELDS:
            values[column] = json.dumps(value, ensure_ascii=False)
        elif isinstance(value, datetime):
            values[column] = to_iso(value)
        else:
            values[column] = value
    values["status_changed_at"] = values["first_seen_at"]
    return values
