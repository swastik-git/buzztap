"""Interfaces the digest depends on."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from buzztap.digest.formatting import Keyboard
from buzztap.domain.control import Controls
from buzztap.domain.evaluation import DigestEntry


class DigestStore(Protocol):
    """Digest candidates and records."""

    def candidates(self) -> list[DigestEntry]:
        """Evaluated stories not yet shown, best first."""
        ...

    def rejected_titles(self, since: datetime) -> list[str]:
        """Titles rejected or posted since a time."""
        ...

    def cooling_titles(self, now: datetime) -> list[str]:
        """Headlines still in cooldown."""
        ...

    def mark_duplicates(self, news_ids: Sequence[int], now: datetime) -> None:
        """Mark stories as already seen."""
        ...

    def create(self, news_ids: Sequence[int]) -> int:
        """Reserve a digest id."""
        ...

    def mark_sent(self, digest_id: int, now: datetime) -> None:
        """Record delivery."""
        ...

    def discard(self, digest_id: int) -> None:
        """Forget an unsent digest."""
        ...


class DigestControls(Protocol):
    """The owner's switches."""

    def controls(self) -> Controls:
        """Current switches."""
        ...

    def set_last_digest_at(self, moment: datetime) -> None:
        """Remember the delivery time."""
        ...


class HtmlSender(Protocol):
    """Sends an HTML message with buttons."""

    async def send_html(self, chat_id: str, text: str, keyboard: Keyboard | None = None) -> bool:
        """Return True if delivered; never raise."""
        ...
