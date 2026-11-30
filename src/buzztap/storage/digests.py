"""Digest candidates, sent digests and votes; implements `DigestStore`."""

import json
import sqlite3
from collections.abc import Sequence
from datetime import datetime

from buzztap.common.clock import to_iso
from buzztap.domain.evaluation import DigestEntry
from buzztap.domain.news import NewsStatus
from buzztap.storage.database import Database

_ENTRY_COLUMNS = (
    "n.id, n.title, n.source_domain, n.news_items, n.edition, n.final_score, n.rule_score, "
    "n.usefulness, n.credibility, n.platform, n.risk_flags, n.flags, n.traffic_label, "
    "n.is_major_update"
)
_POSTED_STATES = ("POSTED", "SHARED_LINK")


class SqliteDigestStore:
    """Everything the digest and the bot's buttons read and write."""

    def __init__(self, database: Database) -> None:
        """Use an already migrated database."""
        self._db = database

    def candidates(self) -> list[DigestEntry]:
        """Evaluated stories not yet shown, best final score first."""
        rows = self._db.conn.execute(
            f"SELECT {_ENTRY_COLUMNS} FROM news AS n WHERE n.status = ? "  # noqa: S608
            "ORDER BY n.final_score DESC, n.rule_score DESC, n.id",
            (NewsStatus.SCORED,),
        )
        return [_to_entry(row) for row in rows]

    def rejected_titles(self, since: datetime) -> list[str]:
        """Titles rejected since a time, plus every headline posted since then."""
        rows = self._db.conn.execute(
            "SELECT title FROM news WHERE status = ? AND status_changed_at >= ? "
            "UNION SELECT headline FROM posts WHERE posted_at >= ? AND headline IS NOT NULL "
            "AND status IN (?, ?)",
            (NewsStatus.REJECTED, to_iso(since), to_iso(since), *_POSTED_STATES),
        )
        return [str(row[0]) for row in rows]

    def cooling_titles(self, now: datetime) -> list[str]:
        """Headlines of posts whose cooldown is still running."""
        rows = self._db.conn.execute(
            "SELECT headline FROM posts WHERE cooldown_until > ? AND headline IS NOT NULL "
            "AND status IN (?, ?)",
            (to_iso(now), *_POSTED_STATES),
        )
        return [str(row[0]) for row in rows]

    def mark_duplicates(self, news_ids: Sequence[int], now: datetime) -> None:
        """Set stories already seen to `SKIPPED_DUP`."""
        self._db.conn.executemany(
            "UPDATE news SET status = ?, status_changed_at = ? WHERE id = ?",
            [(NewsStatus.SKIPPED_DUP, to_iso(now), news_id) for news_id in news_ids],
        )

    def create(self, news_ids: Sequence[int]) -> int:
        """Reserve an unsent digest and return its id (buttons need it before sending)."""
        cursor = self._db.conn.execute("INSERT INTO digests(sent_at) VALUES (NULL)")
        digest_id = int(cursor.lastrowid or 0)
        self._db.conn.executemany(
            "INSERT INTO digest_items(digest_id, position, news_id) VALUES (?, ?, ?)",
            [(digest_id, position, news_id) for position, news_id in enumerate(news_ids, 1)],
        )
        return digest_id

    def mark_sent(self, digest_id: int, now: datetime) -> None:
        """Record delivery and set the digest's stories to `SHORTLISTED`."""
        stamp = to_iso(now)
        self._db.conn.execute("UPDATE digests SET sent_at = ? WHERE id = ?", (stamp, digest_id))
        self._db.conn.execute(
            "UPDATE news SET status = ?, status_changed_at = ? WHERE status = ? AND id IN "
            "(SELECT news_id FROM digest_items WHERE digest_id = ?)",
            (NewsStatus.SHORTLISTED, stamp, NewsStatus.SCORED, digest_id),
        )

    def discard(self, digest_id: int) -> None:
        """Forget a digest that could not be sent."""
        self._db.conn.execute("DELETE FROM digests WHERE id = ?", (digest_id,))

    def reject_digest(self, digest_id: int, now: datetime) -> int:
        """Reject every still-undecided story of a digest and return how many."""
        cursor = self._db.conn.execute(
            "UPDATE news SET status = ?, status_changed_at = ? WHERE status = ? AND id IN "
            "(SELECT news_id FROM digest_items WHERE digest_id = ?)",
            (NewsStatus.REJECTED, to_iso(now), NewsStatus.SHORTLISTED, digest_id),
        )
        return cursor.rowcount

    def vote(self, news_id: int, value: int, now: datetime) -> bool:
        """Store a thumbs up (1) or down (-1); a later vote replaces it.

        Returns:
            False if the story does not exist.
        """
        try:
            self._db.conn.execute(
                "INSERT INTO votes(news_id, vote, voted_at) VALUES (?, ?, ?) "
                "ON CONFLICT(news_id) DO UPDATE SET vote = excluded.vote, "
                "voted_at = excluded.voted_at",
                (news_id, value, to_iso(now)),
            )
        except sqlite3.IntegrityError:
            return False
        return True


def _to_entry(row: sqlite3.Row) -> DigestEntry:
    links = json.loads(row["news_items"] or "[]")
    flags = [*json.loads(row["risk_flags"] or "[]"), *json.loads(row["flags"] or "[]")]
    return DigestEntry(
        id=row["id"],
        title=row["title"],
        publisher=row["source_domain"] or "",
        url=str(links[0].get("url", "")) if links else "",
        edition=row["edition"] or "",
        final_score=row["final_score"] or 0,
        rule_score=row["rule_score"] or 0,
        usefulness=row["usefulness"] or 0,
        credibility=row["credibility"] or 0,
        platform=row["platform"] or "NONE",
        risk_flags=tuple(dict.fromkeys(flags)),
        traffic_label=row["traffic_label"] or "",
        is_major_update=bool(row["is_major_update"]),
    )
