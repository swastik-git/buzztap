"""Interfaces the collector depends on."""

from datetime import datetime
from typing import Protocol

from buzztap.collector.results import FetchResult
from buzztap.domain.news import FeedState, FeedStats, NewsRecord, RecentItem


class Fetcher(Protocol):
    """Downloads a feed."""

    async def fetch(self, url: str, etag: str = "", last_modified: str = "") -> FetchResult:
        """Never raise; report failures in the result."""
        ...


class NewsStore(Protocol):
    """Persists news items."""

    def exists(self, dedupe_key: str) -> bool:
        """Is this key stored?"""
        ...

    def add(self, record: NewsRecord) -> int | None:
        """Insert; return the id, or None for a duplicate key."""
        ...

    def mark_india(self, dedupe_key: str) -> None:
        """Tag an item `india_angle`."""
        ...

    def recent(self, since: datetime) -> list[RecentItem]:
        """Items first seen since a time, oldest first."""
        ...

    def set_momentum(self, news_id: int, momentum: int) -> None:
        """Update momentum."""
        ...

    def expire(self, cutoff: datetime, now: datetime) -> int:
        """Expire old unfinished items; return the count."""
        ...


class FeedStateStore(Protocol):
    """Persists per-feed fetch state."""

    def get(self, source_id: str) -> FeedState:
        """State of a feed, empty if new."""
        ...

    def save(self, state: FeedState) -> None:
        """Store a feed's state."""
        ...


class FeedStatsStore(Protocol):
    """Persists daily feed counts."""

    def add(self, day: str, stats: FeedStats) -> None:
        """Add counts to a day."""
        ...
