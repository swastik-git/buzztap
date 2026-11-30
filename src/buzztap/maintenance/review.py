"""Fortnightly suggestions about which searches to drop or promote.

It only suggests: the owner changes `sources.yaml`.
"""

import logging
from collections.abc import Sequence
from datetime import timedelta

from buzztap.common.clock import Clock, utc_now
from buzztap.ops.ports import MessageSender
from buzztap.sources.holder import SourcesHolder
from buzztap.sources.models import RssQuery
from buzztap.storage.maintenance import QueryResult, SqliteMaintenanceStore

log = logging.getLogger(__name__)

REVIEW_WINDOW = timedelta(days=14)
MIN_SHORTLIST_PCT = 5
PROMOTE_AFTER_POSTS = 2


def suggestions(queries: Sequence[RssQuery], results: Sequence[QueryResult]) -> list[str]:
    """Apply the review rules of the strategy document.

    "No approved post" counts only once something has been posted at all, so a digest-only
    period does not suggest dropping every search.
    """
    by_id = {r.query_id: r for r in results}
    anything_posted = any(r.posted for r in results)
    lines = []
    for query in queries:
        result = by_id.get(query.id, QueryResult(query.id, 0, 0, 0))
        if query.priority == "P2" and result.posted >= PROMOTE_AFTER_POSTS:
            lines.append(f"{query.id}: promote to P1 ({result.posted} approved posts)")
        if not query.active:
            continue
        if result.new_items and result.shown * 100 < result.new_items * MIN_SHORTLIST_PCT:
            lines.append(
                f"{query.id}: consider turning off ({result.shown} of {result.new_items} "
                "new items reached a digest)"
            )
        elif anything_posted and not result.posted:
            lines.append(f"{query.id}: consider turning off (no approved post)")
    return lines


class FeedReview:
    """Sends the suggestions to the Ops bot."""

    def __init__(
        self,
        sources: SourcesHolder,
        store: SqliteMaintenanceStore,
        sender: MessageSender,
        chat_id: str,
        clock: Clock = utc_now,
    ) -> None:
        """Every collaborator is injected."""
        self._sources = sources
        self._store = store
        self._sender = sender
        self._chat_id = chat_id
        self._clock = clock

    async def run(self) -> str:
        """Send the review and return its text."""
        results = self._store.query_results(self._clock() - REVIEW_WINDOW)
        lines = suggestions(self._sources.current.config.rss_queries, results)
        body = "\n".join(lines) if lines else "Every search is earning its place."
        text = f"🔎 Feed review, last {REVIEW_WINDOW.days} days\n{body}"
        await self._sender.send_message(self._chat_id, text, silent=True)
        log.info("feed review sent", extra={"suggestions": len(lines)})
        return text
