"""Exact duplicate keys (build plan Section 8, adjusted as agreed).

The spec keys on search text plus domain, which would merge different articles from one
publisher. Search and direct items are keyed on title plus publisher; trends on the term, so
the same term from the US and India is one item.
"""

from buzztap.common.text import normalise
from buzztap.domain.feeds import FeedItem, FeedKind

_TREND_PREFIX = "trend"


def dedupe_key(kind: FeedKind, item: FeedItem) -> str:
    """Return the value stored in the unique `dedupe_key` column."""
    if kind is FeedKind.TRENDS:
        return f"{_TREND_PREFIX}|{normalise(item.title)}"
    return f"{normalise(item.title)}|{item.publisher_domain}"
