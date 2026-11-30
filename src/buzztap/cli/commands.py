"""What each command does. Each returns the process exit code."""

import asyncio
import logging
import sys
from datetime import timedelta
from pathlib import Path

from buzztap.app.context import build_alerts, build_context
from buzztap.app.runtime import run_app
from buzztap.clients.http import make_client
from buzztap.collector.report import format_feed_report, format_run
from buzztap.collector.results import RunReport
from buzztap.common.clock import utc_now
from buzztap.common.logging import configure_logging
from buzztap.config import Settings
from buzztap.sources.holder import SourcesHolder
from buzztap.sources.loader import SourcesError, load_sources, summarise
from buzztap.storage.database import Database
from buzztap.storage.feed_stats import SqliteFeedStatsStore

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
        0, or 1 if every feed tried failed.
    """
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
    report = asyncio.run(_collect_once(settings, database, sources, force))
    print(format_run(report))
    return EXIT_OK if report.succeeded else EXIT_FAILED


def feeds_report(settings: Settings, days: int) -> int:
    """Print counts per feed for the last `days` days."""
    database = Database(settings.DB_PATH)
    database.migrate()
    since = (utc_now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    rows = SqliteFeedStatsStore(database).report(since)
    database.close()
    print(format_feed_report(rows, days))
    return EXIT_OK


async def _collect_once(
    settings: Settings, database: Database, sources: SourcesHolder, force: bool
) -> RunReport:
    context = build_context(settings, database, sources)
    try:
        return await context.collector.run(force=force)
    finally:
        await context.close()


async def _serve(settings: Settings, database: Database, sources: SourcesHolder) -> None:
    # The context is built inside the event loop that its clients will use.
    await run_app(build_context(settings, database, sources))


async def _report_startup_failure(settings: Settings, database: Database, text: str) -> None:
    async with make_client(settings) as http:
        await build_alerts(settings, database, http).alert("startup_failed", text)
