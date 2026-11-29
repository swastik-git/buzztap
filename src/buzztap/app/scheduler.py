"""Timed jobs."""

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from buzztap.app.context import AppContext
from buzztap.common.clock import utc_now
from buzztap.common.logging import log_context
from buzztap.ops.ports import Alerter

log = logging.getLogger(__name__)

ALIVE_INTERVAL = timedelta(minutes=5)
MISFIRE_GRACE_SEC = 60
# A late collection is still worth running.
COLLECT_MISFIRE_GRACE_SEC = 600
EXPIRE_MINUTE = 40
Job = Callable[[], Awaitable[object]]


def build_scheduler(context: AppContext) -> AsyncIOScheduler:
    """Register every job. The first heartbeat runs immediately; collection waits for its tick."""
    zone = context.settings.zone
    scheduler = AsyncIOScheduler(
        timezone=zone,
        job_defaults={
            "max_instances": 1,
            "coalesce": True,
            "misfire_grace_time": MISFIRE_GRACE_SEC,
        },
    )
    scheduler.add_job(
        guard_job("alive", context.alerts, context.heartbeat.beat),
        IntervalTrigger(seconds=int(ALIVE_INTERVAL.total_seconds()), timezone=zone),
        id="alive",
        name="alive",
        next_run_time=utc_now(),
    )
    scheduler.add_job(
        guard_job("collect", context.alerts, context.collector.run),
        CronTrigger(minute=context.settings.COLLECT_CRON_MINUTE, timezone=zone),
        id="collect",
        name="collect",
        misfire_grace_time=COLLECT_MISFIRE_GRACE_SEC,
    )
    scheduler.add_job(
        guard_job("expire", context.alerts, context.expiry.run),
        CronTrigger(minute=EXPIRE_MINUTE, timezone=zone),
        id="expire",
        name="expire",
    )
    # Phase 2 adds evaluate and digest; Phase 4 the Instagram token refresh;
    # Phase 5 cleanup and the health line.
    return scheduler


def guard_job(name: str, alerter: Alerter, job: Job) -> Callable[[], Awaitable[None]]:
    """Wrap a job so a crash is logged and reported instead of being lost."""

    async def run() -> None:
        with log_context(job=name):
            try:
                await job()
            except Exception as exc:  # the process must survive any job
                log.error("job failed", exc_info=True)
                await alerter.alert(
                    f"unhandled_{name}", f"job '{name}' crashed: {type(exc).__name__}: {exc}"
                )

    return run
