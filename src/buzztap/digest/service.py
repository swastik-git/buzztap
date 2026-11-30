"""Send a digest when there is something new, outside quiet hours."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from buzztap.common.clock import Clock, utc_now
from buzztap.digest.formatting import digest_keyboard, digest_message, fit_to_message
from buzztap.digest.ports import DigestControls, DigestStore, HtmlSender
from buzztap.digest.selection import Selection, SelectionRules, select
from buzztap.domain.evaluation import DigestEntry

log = logging.getLogger(__name__)


class DigestOutcome(StrEnum):
    """How a digest run ended."""

    SENT = "sent"
    NOTHING_NEW = "nothing new"
    PAUSED = "paused"
    QUIET = "quiet hours"
    FAILED = "send failed"


@dataclass(frozen=True)
class DigestReport:
    """What one run did."""

    outcome: DigestOutcome
    picks: int = 0
    duplicates: int = 0


@dataclass(frozen=True)
class DigestConfig:
    """Where to send, when to stay silent and how far back to compare."""

    chat_id: str
    dedupe_window: timedelta
    local_time: Callable[[datetime], datetime]
    is_quiet: Callable[[datetime], bool]


class DigestService:
    """Builds and delivers digests. Safe to repeat: a story is shown once."""

    def __init__(
        self,
        store: DigestStore,
        controls: DigestControls,
        sender: HtmlSender,
        rules: Callable[[], SelectionRules],
        config: DigestConfig,
        *,
        clock: Clock = utc_now,
    ) -> None:
        """`rules` is a callable so a reloaded sources file takes effect."""
        self._store = store
        self._controls = controls
        self._sender = sender
        self._rules = rules
        self._config = config
        self._clock = clock

    async def run(self, *, force: bool = False) -> DigestReport:
        """Send the next digest.

        Args:
            force: Ignore pause and quiet hours.

        Returns:
            The outcome.

        Side effects:
            Marks duplicates, sends one message and sets stories to `SHORTLISTED`.
        """
        now = self._clock()
        blocked = None if force else self._why_silent(now)
        if blocked:
            return DigestReport(blocked)
        selection = self._choose(now)
        if selection.duplicates:
            self._store.mark_duplicates(selection.duplicates, now)
        if not selection.picks:
            return DigestReport(DigestOutcome.NOTHING_NEW, duplicates=len(selection.duplicates))
        picks = tuple(fit_to_message(selection.picks, self._config.local_time(now)))
        sent = await self._deliver(picks, now)
        outcome = DigestOutcome.SENT if sent else DigestOutcome.FAILED
        log.info("digest finished", extra={"outcome": outcome, "picks": len(picks)})
        return DigestReport(outcome, len(picks), len(selection.duplicates))

    def top(self, limit: int) -> tuple[DigestEntry, ...]:
        """The best qualifying stories right now, without sending or changing anything."""
        return self._choose(self._clock()).picks[:limit]

    def _why_silent(self, now: datetime) -> DigestOutcome | None:
        controls = self._controls.controls()
        if controls.paused:
            return DigestOutcome.PAUSED
        if controls.respect_quiet_hours and self._config.is_quiet(now):
            return DigestOutcome.QUIET
        return None

    def _choose(self, now: datetime) -> Selection:
        return select(
            self._store.candidates(),
            self._rules(),
            rejected=self._store.rejected_titles(now - self._config.dedupe_window),
            cooling=self._store.cooling_titles(now),
        )

    async def _deliver(self, picks: tuple[DigestEntry, ...], now: datetime) -> bool:
        digest_id = self._store.create([p.id for p in picks])
        text = digest_message(picks, self._config.local_time(now))
        delivered = await self._sender.send_html(
            self._config.chat_id, text, digest_keyboard(digest_id, picks)
        )
        if not delivered:
            self._store.discard(digest_id)
            return False
        self._store.mark_sent(digest_id, now)
        self._controls.set_last_digest_at(now)
        return True
