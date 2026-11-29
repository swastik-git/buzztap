"""Fuzzy title comparison (rapidfuzz `token_set_ratio`)."""

from collections.abc import Iterable

from rapidfuzz import fuzz

from buzztap.common.text import normalise
from buzztap.domain.news import RecentItem


class TitleIndex:
    """Recently seen stories, searchable by title similarity."""

    def __init__(self, items: Iterable[RecentItem], threshold: int) -> None:
        """Normalise every title once. `threshold` is the minimum similarity, 1-100."""
        self._threshold = threshold
        self._entries = [(normalise(item.title), item) for item in items]

    def add(self, item: RecentItem) -> None:
        """Include a story stored during this run."""
        self._entries.append((normalise(item.title), item))

    def similar(self, title: str) -> list[RecentItem]:
        """Return stored stories whose titles are at least `threshold` similar, oldest first."""
        wanted = normalise(title)
        if not wanted:
            return []
        return [
            item
            for stored, item in self._entries
            if stored and fuzz.token_set_ratio(wanted, stored) >= self._threshold
        ]
