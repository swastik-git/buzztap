"""Interfaces the bot's commands and buttons depend on."""

from datetime import datetime
from typing import Protocol

from buzztap.domain.control import Controls, PeriodStats, Visitor
from buzztap.domain.evaluation import DigestEntry
from buzztap.domain.news import FeedStats


class BotStore(Protocol):
    """Switches and counts."""

    def controls(self) -> Controls:
        """Current switches."""
        ...

    def set_paused(self, paused: bool) -> None:
        """Stop or resume digests."""
        ...

    def set_respect_quiet_hours(self, respect: bool) -> None:
        """Keep or ignore quiet hours."""
        ...

    def last_digest_at(self) -> str:
        """When the last digest was sent, or empty."""
        ...

    def status_counts(self) -> dict[str, int]:
        """Stories per status."""
        ...

    def llm_requests(self, day: str) -> int:
        """AI requests on a UTC day."""
        ...

    def stats(self, since: datetime) -> PeriodStats:
        """Counts since a time."""
        ...


class ButtonStore(Protocol):
    """What the digest buttons write."""

    def vote(self, news_id: int, value: int, now: datetime) -> bool:
        """Store a thumbs up or down."""
        ...

    def reject_digest(self, digest_id: int, now: datetime) -> int:
        """Reject a digest's undecided stories."""
        ...


class FeedReports(Protocol):
    """Per-feed counts."""

    def report(self, since_day: str) -> list[FeedStats]:
        """Totals since a day."""
        ...


class TopStories(Protocol):
    """The best stories right now."""

    def top(self, limit: int) -> tuple[DigestEntry, ...]:
        """Up to `limit` qualifying stories."""
        ...


class Reloader(Protocol):
    """Reloads `sources.yaml`."""

    def reload(self) -> tuple[bool, str]:
        """Return whether it worked and a message."""
        ...


class VisitorStore(Protocol):
    """People who messaged the bot."""

    def needs_notice(self, visitor: Visitor) -> bool:
        """Remember them; True until the owner has been told."""
        ...

    def mark_notified(self, user_id: int) -> None:
        """The owner has been told."""
        ...

    def total(self) -> int:
        """Different people so far."""
        ...
