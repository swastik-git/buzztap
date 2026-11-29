"""Run until told to stop; reload the sources file on SIGHUP."""

import asyncio
import logging
import signal
import sys

from buzztap.app.context import AppContext
from buzztap.app.scheduler import build_scheduler
from buzztap.ops.ports import Alerter
from buzztap.sources.holder import SourcesHolder

log = logging.getLogger(__name__)


async def run_app(context: AppContext, stop: asyncio.Event | None = None) -> None:
    """Start the scheduler and wait.

    Args:
        context: Wired application objects.
        stop: Set it to shut down; SIGTERM and SIGINT set it too.

    Side effects:
        Closes the context before returning.
    """
    stop = stop or asyncio.Event()
    pending: set[asyncio.Task[None]] = set()
    _install_signal_handlers(context, stop, pending)
    scheduler = build_scheduler(context)
    scheduler.start()
    log.info("BuzzTap started", extra={"dry_run": context.settings.DRY_RUN})
    try:
        await stop.wait()
    finally:
        log.info("BuzzTap stopping")
        scheduler.shutdown(wait=False)
        await context.close()


async def reload_sources(sources: SourcesHolder, alerter: Alerter) -> None:
    """Reload sources.yaml and alert the owner if it is invalid."""
    ok, message = sources.reload()
    log.info("reload requested", extra={"ok": ok})
    if not ok:
        await alerter.alert(
            "sources_invalid", f"sources.yaml reload failed, old config kept.\n{message}"
        )


def _install_signal_handlers(
    context: AppContext, stop: asyncio.Event, pending: set[asyncio.Task[None]]
) -> None:
    # A platform check (not try/except) so the type checker understands it on every OS.
    if sys.platform == "win32":
        log.debug("signal handlers are not supported on Windows; use Ctrl+C to stop")
        return
    loop = asyncio.get_running_loop()

    def reload() -> None:
        task = loop.create_task(reload_sources(context.sources, context.alerts))
        # Keep a reference so the task is not garbage collected while running.
        pending.add(task)
        task.add_done_callback(pending.discard)

    loop.add_signal_handler(signal.SIGHUP, reload)
    loop.add_signal_handler(signal.SIGTERM, stop.set)
    loop.add_signal_handler(signal.SIGINT, stop.set)
