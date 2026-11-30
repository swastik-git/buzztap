"""Drafts; implements the drafter's `DraftStore` interface."""

import json
import sqlite3
from collections.abc import Sequence
from datetime import datetime

from buzztap.common.clock import Clock, from_iso, to_iso, utc_now
from buzztap.domain.drafting import Draft, DraftSource, DraftStatus, NewDraft, PostCopy
from buzztap.domain.news import NewsStatus
from buzztap.storage.database import Database

_EDIT_PREFIX = "edit:"


class SqliteDraftStore:
    """Reads stories and stores drafts."""

    def __init__(self, database: Database, clock: Clock = utc_now) -> None:
        """Use an already migrated database."""
        self._db = database
        self._clock = clock

    def source(self, news_id: int) -> DraftSource | None:
        """Return the story to write about."""
        row = self._db.conn.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()
        if row is None:
            return None
        links = json.loads(row["news_items"] or "[]")
        first = links[0] if links else {}
        return DraftSource(
            news_id=news_id,
            title=row["title"],
            publisher=row["source_domain"] or str(first.get("source", "")),
            url=str(first.get("url", "")),
            snippet=str(first.get("snippet", "")),
            status=row["status"],
            dedupe_key=row["dedupe_key"],
            india_angle=bool(row["india_angle"]),
            published_at=from_iso(row["pub_at"]) if row["pub_at"] else None,
            language=row["language"] or "",
        )

    def create(self, new: NewDraft) -> Draft:
        """Store a ready draft, supersede older ready ones and mark the story `DRAFTED`."""
        now = to_iso(self._clock())
        news_id = new.news_id
        self._db.conn.execute(
            "UPDATE drafts SET status = ? WHERE news_id = ? AND status = ?",
            (DraftStatus.SUPERSEDED, news_id, DraftStatus.READY),
        )
        row = {**_columns(new), "status": DraftStatus.READY, "created_at": now}
        # Column names come from `_columns`, never from outside.
        insert = (
            f"INSERT INTO drafts({', '.join(row)}) "  # noqa: S608
            f"VALUES ({', '.join('?' for _ in row)})"
        )
        cursor = self._db.conn.execute(insert, tuple(row.values()))
        self._db.conn.execute(
            "UPDATE news SET status = ?, status_changed_at = ? WHERE id = ? AND status != ?",
            (NewsStatus.DRAFTED, now, news_id, NewsStatus.DRAFTED),
        )
        draft = self.get(int(cursor.lastrowid or 0))
        assert draft is not None  # noqa: S101 - just inserted
        return draft

    def get(self, draft_id: int) -> Draft | None:
        """Return a draft."""
        row = self._db.conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        return None if row is None else _to_draft(row)

    def update(self, draft_id: int, copy: PostCopy, warnings: Sequence[str]) -> Draft | None:
        """Replace the text of a ready draft; None if it is not ready."""
        cursor = self._db.conn.execute(
            "UPDATE drafts SET x_text = ?, ig_caption = ?, warnings = ? "
            "WHERE id = ? AND status = ?",
            (
                copy.x_text,
                copy.ig_caption,
                json.dumps(list(warnings), ensure_ascii=False),
                draft_id,
                DraftStatus.READY,
            ),
        )
        return self.get(draft_id) if cursor.rowcount == 1 else None

    def reject(self, draft_id: int, now: datetime) -> bool:
        """Reject a ready draft and its story; False if it was not ready."""
        cursor = self._db.conn.execute(
            "UPDATE drafts SET status = ? WHERE id = ? AND status = ?",
            (DraftStatus.REJECTED, draft_id, DraftStatus.READY),
        )
        if cursor.rowcount != 1:
            return False
        self._db.conn.execute(
            "UPDATE news SET status = ?, status_changed_at = ? "
            "WHERE id = (SELECT news_id FROM drafts WHERE id = ?) AND status != ?",
            (NewsStatus.REJECTED, to_iso(now), draft_id, NewsStatus.POSTED),
        )
        return True

    def remember_edit(self, message_id: int, value: str) -> None:
        """Note which draft and field a "reply with the new text" prompt is about."""
        self._db.kv_set(f"{_EDIT_PREFIX}{message_id}", value)

    def pending_edit(self, message_id: int) -> str:
        """The note for a prompt message, or empty."""
        return self._db.kv_get(f"{_EDIT_PREFIX}{message_id}") or ""


def _columns(new: NewDraft) -> dict[str, object]:
    copy = new.copy
    return {
        "news_id": new.news_id,
        "x_text": copy.x_text,
        "ig_caption": copy.ig_caption,
        "hashtags": _to_json(copy.hashtags),
        "card_title": copy.card_title,
        "card_sub": copy.card_sub,
        "card_points": _to_json(copy.card_points),
        "card_path": new.card_path,
        "card_url": new.card_url,
        "alt_text": copy.alt_text,
        "model_used": new.model_used,
        "warnings": _to_json(new.warnings),
        "source_url": new.source_url,
    }


def _to_json(values: Sequence[str]) -> str:
    return json.dumps(list(values), ensure_ascii=False)


def _to_draft(row: sqlite3.Row) -> Draft:
    return Draft(
        id=row["id"],
        news_id=row["news_id"],
        copy=PostCopy(
            x_text=row["x_text"] or "",
            ig_caption=row["ig_caption"] or "",
            hashtags=tuple(json.loads(row["hashtags"] or "[]")),
            card_title=row["card_title"] or "",
            card_sub=row["card_sub"] or "",
            alt_text=row["alt_text"] or "",
            card_points=tuple(json.loads(row["card_points"] or "[]")),
        ),
        card_path=row["card_path"] or "",
        card_url=row["card_url"] or "",
        model_used=row["model_used"] or "",
        status=DraftStatus(row["status"]),
        warnings=tuple(json.loads(row["warnings"] or "[]")),
        source_url=row["source_url"] or "",
    )
