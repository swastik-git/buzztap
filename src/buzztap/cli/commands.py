"""What each command does. Each returns the process exit code."""

import asyncio
import logging
import sys
from pathlib import Path

from buzztap.app.context import build_alerts, build_context
from buzztap.app.runtime import run_app
from buzztap.clients.http import make_client
from buzztap.common.logging import configure_logging
from buzztap.config import Settings
from buzztap.sources.holder import SourcesHolder
from buzztap.sources.loader import SourcesError, load_sources, summarise
from buzztap.storage.database import Database

log = logging.getLogger(__name__)

EXIT_OK = 0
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


async def _serve(settings: Settings, database: Database, sources: SourcesHolder) -> None:
    # The context is built inside the event loop that its clients will use.
    await run_app(build_context(settings, database, sources))


async def _report_startup_failure(settings: Settings, database: Database, text: str) -> None:
    async with make_client(settings) as http:
        await build_alerts(settings, database, http).alert("startup_failed", text)
