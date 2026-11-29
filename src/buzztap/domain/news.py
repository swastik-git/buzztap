"""What is stored about news and about each feed."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class NewsStatus(StrEnum):
    """Life cycle of a news item (build plan Section 5)."""

    NEW = "NEW"
    SCORED = "SCORED"
    SHORTLISTED = "SHORTLISTED"
    DRAFTED = "DRAFTED"
    APPROVED = "APPROVED"
    POSTED = "POSTED"
    REJECTED = "REJECTED"
    SKIPPED_DUP = "SKIPPED_DUP"
    SKIPPED_RISK = "SKIPPED_RISK"
    EXPIRED = "EXPIRED"


# Items in these states are finished and never expire.
FINAL_STATUSES = (
    NewsStatus.POSTED,
    NewsStatus.REJECTED,
    NewsStatus.SKIPPED_DUP,
    NewsStatus.SKIPPED_RISK,
    NewsStatus.EXPIRED,
)


@dataclass(frozen=True)
class NewsRecord:
    """A new row of the `news` table."""

    dedupe_key: str
    title: str
    status: NewsStatus
    first_seen_at: datetime
    query: str
    query_id: str
    edition: str
    geo: str | None
    source_feed: str
    source_domain: str
    source_tier: str
    india_angle: bool
    language: str
    flags: tuple[str, ...] = ()
    matched_keywords: tuple[str, ...] = ()
    news_items: tuple[dict[str, str], ...] = ()
    traffic_label: str = ""
    approx_traffic: int | None = None
    published_at: datetime | None = None
    rule_score: int = 0
    momentum: int = 0
    novelty: int = 0
    credibility: int = 0
    monetisation: int = 0


@dataclass(frozen=True)
class RecentItem:
    """The parts of a stored item used to compare new items against it."""

    id: int
    title: str
    status: NewsStatus
    first_seen_at: datetime
    source_domain: str
    query_id: str
    approx_traffic: int | None = None


@dataclass(frozen=True)
class FeedState:
    """What is remembered between two fetches of one feed."""

    source_id: str
    etag: str = ""
    last_modified: str = ""
    last_fetched_at: datetime | None = None
    failures: int = 0
    backoff_until: datetime | None = None


@dataclass(frozen=True)
class FeedStats:
    """Counts for one feed, added up per day."""

    query_id: str
    fetched: int = 0
    new_after_dedupe: int = 0
    blocked: int = 0
    shortlisted: int = 0
    approved: int = 0
    errors: int = 0
    last_http: str = field(default="")
