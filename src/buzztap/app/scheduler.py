"""Timed jobs."""

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.base import BaseTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from buzztap.app.context import AppContext
from buzztap.common.clock import utc_now
from buzztap.common.logging import log_context
from buzztap.ops.ports import Alerter

log = logging.getLogger(__name__)

ALIVE_INTERVAL = timedelta(minutes=5)
MISFIRE_GRACE_SEC = 60
# A late collection or evaluation is still worth running.
LATE_RUN_JOBS = ("collect", "evaluate")
LATE_RUN_GRACE_SEC = 600
EXPIRE_MINUTE = 40
EVALUATE_MINUTE = 15
RECOVER_MINUTE = 50
# Weekly Instagram token refresh (build plan Section 13).
TOKEN_REFRESH = {"day_of_week": "sun", "hour": 3, "minute": 10}
Job = Callable[[], Awaitable[object]]


def build_scheduler(context: AppContext) -> AsyncIOScheduler:
    """Register every job. The first heartbeat runs immediately; the rest wait for their tick."""
    zone = context.settings.zone
    scheduler = AsyncIOScheduler(
        timezone=zone,
        job_defaults={
            "max_instances": 1,
            "coalesce": True,
            "misfire_grace_time": MISFIRE_GRACE_SEC,
        },
    )
    _add_job(
        scheduler,
        context,
        "alive",
        context.heartbeat.beat,
        IntervalTrigger(seconds=int(ALIVE_INTERVAL.total_seconds()), timezone=zone),
        next_run_time=utc_now(),
    )
    for name, job, trigger in _timed_jobs(context):
        _add_job(scheduler, context, name, job, trigger)
    # Phase 5 adds card cleanup, backups, the health line and the feed review.
    return scheduler


def _timed_jobs(context: AppContext) -> list[tuple[str, Job, CronTrigger]]:
    settings = context.settings
    zone = settings.zone
    return [
        (
            "collect",
            context.collector.run,
            CronTrigger(minute=settings.COLLECT_CRON_MINUTE, timezone=zone),
        ),
        ("expire", context.expiry.run, CronTrigger(minute=EXPIRE_MINUTE, timezone=zone)),
        (
            "recover",
            context.pipeline.publishing.publisher.recover,
            CronTrigger(minute=RECOVER_MINUTE, timezone=zone),
        ),
        (
            "token",
            context.pipeline.publishing.tokens.refresh,
            CronTrigger(timezone=zone, **TOKEN_REFRESH),
        ),
        (
            "evaluate",
            context.pipeline.evaluate_and_digest,
            CronTrigger(
                hour=f"*/{settings.EVAL_EVERY_HOURS}", minute=EVALUATE_MINUTE, timezone=zone
            ),
        ),
    ]


def _add_job(
    scheduler: AsyncIOScheduler,
    context: AppContext,
    name: str,
    job: Job,
    trigger: BaseTrigger,
    **options: object,
) -> None:
    if name in LATE_RUN_JOBS:
        options["misfire_grace_time"] = LATE_RUN_GRACE_SEC
    scheduler.add_job(guard_job(name, context.alerts, job), trigger, id=name, name=name, **options)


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
