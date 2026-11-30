"""The daily health line and the disk check."""

import logging
import shutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from buzztap.common.clock import Clock, utc_now
from buzztap.llm.ports import UsageStore
from buzztap.ops.ports import Alerter, MessageSender
from buzztap.storage.maintenance import SqliteMaintenanceStore

log = logging.getLogger(__name__)

MIN_FREE_DISK_PCT = 15
_DAY = timedelta(days=1)


def free_disk_pct(folder: Path) -> int:
    """Free space on the disk holding `folder`."""
    usage = shutil.disk_usage(folder)
    return usage.free * 100 // usage.total


class DiskCheck:
    """Alerts when the data disk is nearly full."""

    def __init__(
        self, folder: Path, alerts: Alerter, measure: Callable[[Path], int] = free_disk_pct
    ) -> None:
        """`measure` is replaceable for tests."""
        self._folder = folder
        self._alerts = alerts
        self._measure = measure

    async def run(self) -> int:
        """Return the free percentage, alerting below the limit."""
        free = self._measure(self._folder)
        if free < MIN_FREE_DISK_PCT:
            await self._alerts.alert("disk_low", f"only {free}% of the data disk is free")
        return free


@dataclass(frozen=True)
class HealthDeps:
    """Collaborators of the daily health line."""

    store: SqliteMaintenanceStore
    usage: UsageStore
    sender: MessageSender
    chat_id: str
    groq_daily_requests: int
    token_check: Callable[[], Awaitable[object]]


class DailyHealth:
    """One silent line a day to the Ops bot (build plan Section 12)."""

    def __init__(self, deps: HealthDeps, clock: Clock = utc_now) -> None:
        """Every collaborator is injected."""
        self._deps = deps
        self._clock = clock

    async def run(self) -> str:
        """Send the line and check the Instagram token expiry."""
        now = self._clock()
        counts = self._deps.store.day_counts(now - _DAY)
        used = self._deps.usage.totals(now.strftime("%Y-%m-%d"), "groq").requests
        percent = used * 100 // self._deps.groq_daily_requests
        line = (
            f"🩺 BuzzTap, last 24 h: items {counts.items} · digests {counts.digests} · "
            f"drafts {counts.drafts} · posts {counts.posts} · Groq {percent}%"
        )
        await self._deps.sender.send_message(self._deps.chat_id, line, silent=True)
        await self._deps.token_check()
        log.info("health line sent")
        return line
