"""Queries for the health line, card cleanup, feed review and backups."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from buzztap.common.clock import to_iso
from buzztap.storage.database import Database


@dataclass(frozen=True)
class DayCounts:
    """What happened since a time."""

    items: int
    digests: int
    drafts: int
    posts: int


@dataclass(frozen=True)
class OldCard:
    """A card file older than the retention period."""

    draft_id: int
    card_path: str
    card_url: str


@dataclass(frozen=True)
class QueryResult:
    """How useful one feed was."""

    query_id: str
    new_items: int
    shown: int
    posted: int


class SqliteMaintenanceStore:
    """Read-mostly queries for scheduled upkeep."""

    def __init__(self, database: Database) -> None:
        """Use an already migrated database."""
        self._db = database

    def day_counts(self, since: datetime) -> DayCounts:
        """Items, digests, drafts and posts since a time."""
        start = to_iso(since)

        def count(sql: str) -> int:
            return int(self._db.conn.execute(sql, (start,)).fetchone()[0])

        return DayCounts(
            items=count("SELECT COUNT(*) FROM news WHERE first_seen_at >= ?"),
            digests=count("SELECT COUNT(*) FROM digests WHERE sent_at >= ?"),
            drafts=count("SELECT COUNT(*) FROM drafts WHERE created_at >= ?"),
            posts=count(
                "SELECT COUNT(*) FROM posts WHERE posted_at >= ? "
                "AND status IN ('POSTED', 'SHARED_LINK')"
            ),
        )

    def old_cards(self, before: datetime) -> list[OldCard]:
        """Cards of drafts created before a time that still have a file or URL.

        Drafts still open or publishing are left alone.
        """
        rows = self._db.conn.execute(
            "SELECT id, card_path, card_url FROM drafts WHERE created_at < ? "
            "AND status NOT IN ('PUBLISHING') AND (card_path != '' OR card_url != '')",
            (to_iso(before),),
        )
        return [OldCard(r["id"], r["card_path"] or "", r["card_url"] or "") for r in rows]

    def forget_card(self, draft_id: int, *, path: bool, url: bool) -> None:
        """Clear the stored location of deleted card files."""
        if path:
            self._db.conn.execute("UPDATE drafts SET card_path = '' WHERE id = ?", (draft_id,))
        if url:
            self._db.conn.execute("UPDATE drafts SET card_url = '' WHERE id = ?", (draft_id,))

    def query_results(self, since: datetime) -> list[QueryResult]:
        """New, shown and posted stories per feed since a time."""
        rows = self._db.conn.execute(
            "SELECT n.query_id, "
            "SUM(n.status != 'SKIPPED_DUP' AND n.status != 'SKIPPED_RISK') AS fresh, "
            "SUM(EXISTS(SELECT 1 FROM digest_items AS i WHERE i.news_id = n.id)) AS shown, "
            "SUM(EXISTS(SELECT 1 FROM posts AS p WHERE p.news_id = n.id "
            "AND p.status IN ('POSTED', 'SHARED_LINK'))) AS posted "
            "FROM news AS n WHERE n.first_seen_at >= ? GROUP BY n.query_id ORDER BY n.query_id",
            (to_iso(since),),
        )
        return [
            QueryResult(r["query_id"], int(r["fresh"]), int(r["shown"]), int(r["posted"]))
            for r in rows
        ]

    def backup(self, target: Path) -> None:
        """Copy the live database safely with SQLite's online backup."""
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(target)) as copy:
            self._db.conn.backup(copy)
