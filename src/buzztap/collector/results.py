"""Outcomes of fetching and processing feeds."""

from dataclasses import dataclass
from enum import StrEnum

from buzztap.domain.feeds import FeedItem
from buzztap.domain.news import FeedStats


class FetchStatus(StrEnum):
    """How a fetch ended."""

    OK = "ok"
    NOT_MODIFIED = "not_modified"
    ERROR = "error"


@dataclass(frozen=True)
class FetchResult:
    """What a fetch returned."""

    status: FetchStatus
    http: str  # status code, or the error name
    content: bytes = b""
    etag: str = ""
    last_modified: str = ""
    retry_after: int | None = None


@dataclass(frozen=True)
class ParsedFeed:
    """Items found, and whether the document itself was unreadable."""

    items: tuple[FeedItem, ...] = ()
    malformed: bool = False


@dataclass(frozen=True)
class RunReport:
    """Totals of one collector run."""

    feeds: tuple[FeedStats, ...] = ()

    @property
    def due(self) -> int:
        """Feeds that were fetched in this run."""
        return len(self.feeds)

    @property
    def failed(self) -> int:
        """Feeds that failed."""
        return sum(1 for f in self.feeds if f.errors)

    @property
    def fetched(self) -> int:
        """Items found."""
        return sum(f.fetched for f in self.feeds)

    @property
    def new(self) -> int:
        """New items stored for review."""
        return sum(f.new_after_dedupe for f in self.feeds)

    @property
    def blocked(self) -> int:
        """New items stored as blocked."""
        return sum(f.blocked for f in self.feeds)

    @property
    def succeeded(self) -> bool:
        """A run succeeds unless every feed it tried failed."""
        return self.due == 0 or self.failed < self.due
