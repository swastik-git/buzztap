"""What each command does. Each returns the process exit code."""

import asyncio
import logging
import sys
from collections.abc import Awaitable, Callable
from datetime import timedelta
from pathlib import Path

from buzztap.app.context import AppContext, build_alerts, build_context
from buzztap.app.runtime import run_app
from buzztap.app.upkeep_wiring import BACKUP_FOLDER
from buzztap.clients.http import make_client
from buzztap.collector.report import format_feed_report, format_run
from buzztap.common.clock import utc_now
from buzztap.common.logging import configure_logging
from buzztap.config import Settings
from buzztap.digest.service import DigestOutcome
from buzztap.maintenance.backup import Backup
from buzztap.sources.holder import SourcesHolder
from buzztap.sources.loader import SourcesError, load_sources, summarise
from buzztap.storage.database import Database
from buzztap.storage.feed_stats import SqliteFeedStatsStore
from buzztap.storage.maintenance import SqliteMaintenanceStore

log = logging.getLogger(__name__)

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_CONFIG_ERROR = 2


def validate_sources(settings: Settings, path: str | None) -> int:
    """Print a summary and warnings, or every error."""
    try:
        loaded = load_sources(Path(path) if path else settings.SOURCES_FILE)
    except SourcesError as exc:
        print(exc, file=sys.stderr)
        return EXIT_CONFIG_ERROR
    print(f"OK: {loaded.path}")
    print(summarise(loaded))
    if loaded.warnings:
        print(f"\n{len(loaded.warnings)} warning(s):")
        for warning in loaded.warnings:
            print(f"  - {warning}")
    return EXIT_OK


def run(settings: Settings) -> int:
    """Start the app; fail fast, and tell the owner, if sources.yaml is invalid."""
    configure_logging(settings.LOG_LEVEL, settings.secret_values())
    database = Database(settings.DB_PATH)
    database.migrate()
    sources = SourcesHolder(settings.SOURCES_FILE)
    try:
        sources.load()
    except SourcesError as exc:
        log.error("cannot start: %s", exc)
        asyncio.run(_report_startup_failure(settings, database, f"cannot start.\n{exc}"))
        database.close()
        return EXIT_CONFIG_ERROR
    try:
        asyncio.run(_serve(settings, database, sources))
    except KeyboardInterrupt:
        log.info("interrupted")
    return EXIT_OK


def collect(settings: Settings, *, force: bool = False) -> int:
    """Run the collector once and print what it did.

    Returns:
        0, 1 if every feed tried failed, or 2 for a bad sources file.
    """

    async def action(context: AppContext) -> int:
        report = await context.collector.run(force=force)
        print(format_run(report))
        return EXIT_OK if report.succeeded else EXIT_FAILED

    return _run_once(settings, action)


def evaluate(settings: Settings) -> int:
    """Judge the next batch of stories with the AI and print the result."""

    async def action(context: AppContext) -> int:
        report = await context.pipeline.evaluator.run()
        if not report.succeeded:
            print(f"Evaluation failed: {report.error}", file=sys.stderr)
            return EXIT_FAILED
        if not report.sent:
            print("No new story to evaluate.")
            return EXIT_OK
        print(
            f"Sent {report.sent} stories to {report.model}: "
            f"{report.scored} scored, {report.risky} skipped as risky."
        )
        return EXIT_OK

    return _run_once(settings, action)


def digest(settings: Settings, *, force: bool = False) -> int:
    """Send a digest of evaluated stories now.

    Returns:
        0, or 1 if Telegram did not accept it.
    """

    async def action(context: AppContext) -> int:
        report = await context.pipeline.digest.run(force=force)
        print(
            f"Digest: {report.outcome.value}; {report.picks} stories, "
            f"{report.duplicates} already seen."
        )
        if report.outcome in (DigestOutcome.QUIET, DigestOutcome.PAUSED):
            print("Use --force to send anyway.")
        return EXIT_FAILED if report.outcome is DigestOutcome.FAILED else EXIT_OK

    return _run_once(settings, action)


def backup(settings: Settings) -> int:
    """Write a database backup and print its path."""
    database = Database(settings.DB_PATH)
    database.migrate()
    folder = settings.DB_PATH.parent / BACKUP_FOLDER
    path = Backup(SqliteMaintenanceStore(database), folder).run()
    database.close()
    print(f"Backup written: {path}")
    return EXIT_OK


def _run_once(settings: Settings, action: Callable[[AppContext], Awaitable[int]]) -> int:
    """Load settings, database and sources, then run one action with the app's objects."""
    configure_logging(settings.LOG_LEVEL, settings.secret_values())
    database = Database(settings.DB_PATH)
    database.migrate()
    sources = SourcesHolder(settings.SOURCES_FILE)
    try:
        sources.load()
    except SourcesError as exc:
        print(exc, file=sys.stderr)
        database.close()
        return EXIT_CONFIG_ERROR

    async def run() -> int:
        context = build_context(settings, database, sources)
        try:
            return await action(context)
        finally:
            await context.close()

    return asyncio.run(run())


def feeds_report(settings: Settings, days: int) -> int:
    """Print counts per feed for the last `days` days."""
    database = Database(settings.DB_PATH)
    database.migrate()
    since = (utc_now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    rows = SqliteFeedStatsStore(database).report(since)
    database.close()
    print(format_feed_report(rows, days))
    return EXIT_OK


async def _serve(settings: Settings, database: Database, sources: SourcesHolder) -> None:
    # The context is built inside the event loop that its clients will use.
    await run_app(build_context(settings, database, sources))


async def _report_startup_failure(settings: Settings, database: Database, text: str) -> None:
    async with make_client(settings) as http:
        await build_alerts(settings, database, http).alert("startup_failed", text)
