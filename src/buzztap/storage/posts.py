"""Posts and the publishing lock; implements the publisher's `PostStore` interface."""

import sqlite3
from collections.abc import Collection

from buzztap.common.clock import Clock, to_iso, utc_now
from buzztap.domain.drafting import DraftStatus
from buzztap.domain.news import NewsStatus
from buzztap.domain.publishing import PendingPost, Platform, PostStatus, Published
from buzztap.storage.database import Database


class SqlitePostStore:
    """Every change that decides whether something is posted."""

    def __init__(self, database: Database, clock: Clock = utc_now) -> None:
        """Use an already migrated database."""
        self._db = database
        self._clock = clock

    def lock(self, draft_id: int) -> bool:
        """Move a ready draft to `PUBLISHING`. False means someone else has it."""
        cursor = self._db.conn.execute(
            "UPDATE drafts SET status = ? WHERE id = ? AND status = ?",
            (DraftStatus.PUBLISHING, draft_id, DraftStatus.READY),
        )
        return cursor.rowcount == 1

    def unlock(self, draft_id: int) -> None:
        """Return a draft that was not published to `READY`."""
        self._db.conn.execute(
            "UPDATE drafts SET status = ? WHERE id = ? AND status = ?",
            (DraftStatus.READY, draft_id, DraftStatus.PUBLISHING),
        )

    def start(self, draft_id: int, platform: Platform, status: PostStatus) -> int | None:
        """Record a post. None if this draft already has a live post on the platform."""
        try:
            cursor = self._db.conn.execute(
                "INSERT INTO posts(draft_id, news_id, dedupe_key, headline, platform, status) "
                "SELECT d.id, n.id, n.dedupe_key, n.title, ?, ? FROM drafts AS d "
                "JOIN news AS n ON n.id = d.news_id WHERE d.id = ?",
                (platform, status, draft_id),
            )
        except sqlite3.IntegrityError:
            return None
        return int(cursor.lastrowid) if cursor.rowcount == 1 and cursor.lastrowid else None

    def set_container(self, post_id: int, container_id: str) -> None:
        """Save the Instagram container before publishing it."""
        self._db.conn.execute(
            "UPDATE posts SET container_id = ? WHERE id = ?", (container_id, post_id)
        )

    def fail(self, post_id: int, draft_id: int, error: str) -> None:
        """Mark a post failed and reopen its draft."""
        self._db.conn.execute(
            "UPDATE posts SET status = ?, error = ? WHERE id = ?",
            (PostStatus.FAILED, error, post_id),
        )
        self.unlock(draft_id)

    def finish(self, result: Published) -> None:
        """Mark the post, its draft and its story as posted and start the cooldown."""
        now = to_iso(self._clock())
        self._db.conn.execute(
            "UPDATE posts SET status = ?, external_id = ?, permalink = ?, posted_at = ?, "
            "cooldown_until = ?, error = NULL WHERE id = ?",
            (
                PostStatus.POSTED,
                result.external_id,
                result.permalink,
                now,
                to_iso(result.cooldown_until),
                result.post_id,
            ),
        )
        self._db.conn.execute(
            "UPDATE drafts SET status = ? WHERE id = ?", (DraftStatus.POSTED, result.draft_id)
        )
        self._mark_story_posted(result.draft_id, now)

    def record_shared(self, draft_id: int, cooldown_until: str) -> bool:
        """Record an X share the owner confirmed. False if already recorded."""
        post_id = self.start(draft_id, Platform.X, PostStatus.SHARED_LINK)
        if post_id is None:
            return False
        now = to_iso(self._clock())
        self._db.conn.execute(
            "UPDATE posts SET posted_at = ?, cooldown_until = ? WHERE id = ?",
            (now, cooldown_until, post_id),
        )
        self._mark_story_posted(draft_id, now)
        return True

    def pending(self) -> list[PendingPost]:
        """Instagram posts still waiting for confirmation."""
        rows = self._db.conn.execute(
            "SELECT id, draft_id, container_id FROM posts WHERE status = ? AND platform = ?",
            (PostStatus.PUBLISHING, Platform.INSTAGRAM),
        )
        return [PendingPost(r["id"], r["draft_id"], r["container_id"] or "") for r in rows]

    def release_orphans(self, active: Collection[int] = ()) -> int:
        """Reopen drafts locked without any post (a crash before the first request).

        Args:
            active: Drafts being published right now, which stay locked.
        """
        rows = self._db.conn.execute(
            "SELECT id FROM drafts WHERE status = ? AND id NOT IN "
            "(SELECT draft_id FROM posts WHERE status = ?)",
            (DraftStatus.PUBLISHING, PostStatus.PUBLISHING),
        )
        orphans = [r["id"] for r in rows if r["id"] not in active]
        for draft_id in orphans:
            self.unlock(draft_id)
        return len(orphans)

    def _mark_story_posted(self, draft_id: int, now: str) -> None:
        self._db.conn.execute(
            "UPDATE news SET status = ?, status_changed_at = ? "
            "WHERE id = (SELECT news_id FROM drafts WHERE id = ?)",
            (NewsStatus.POSTED, now, draft_id),
        )
