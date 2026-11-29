"""Checks that need no network: settings, sources file, database and disk."""

import shutil

from buzztap.doctor.deps import DoctorDeps
from buzztap.doctor.results import CheckResult, fail, ok, warn
from buzztap.sources.loader import SourcesError, load_sources

MIN_FREE_DISK_PCT = 15


async def check_config(deps: DoctorDeps) -> list[CheckResult]:
    """Show the mode the app would run in."""
    settings = deps.settings
    mode = "DRY_RUN=true (nothing is published)" if settings.DRY_RUN else "DRY_RUN=false (LIVE)"
    return [ok("settings", f"{mode}; TZ={settings.TZ}")]


async def check_sources(deps: DoctorDeps) -> list[CheckResult]:
    """Validate sources.yaml."""
    try:
        loaded = load_sources(deps.settings.SOURCES_FILE)
    except SourcesError as exc:
        return [fail("sources.yaml", str(exc))]
    cfg = loaded.config
    detail = (
        f"{len(cfg.active_queries)}/{len(cfg.rss_queries)} queries active, "
        f"{len(cfg.keywords)} keywords"
    )
    if loaded.warnings:
        detail += f"; {len(loaded.warnings)} warning(s), see validate-sources"
    return [ok("sources.yaml", detail)]


async def check_database(deps: DoctorDeps) -> list[CheckResult]:
    """Create and migrate the database, then report its health and free disk."""
    database = deps.database
    applied = database.migrate()
    integrity, mode = database.integrity_check(), database.journal_mode()
    detail = f"integrity={integrity}, journal={mode}, migrations applied now: {len(applied)}"
    healthy = integrity == "ok" and mode == "wal"
    usage = shutil.disk_usage(database.path.parent)
    free = usage.free * 100 // usage.total
    disk = ok if free >= MIN_FREE_DISK_PCT else warn
    return [(ok if healthy else fail)("database", detail), disk("disk", f"{free}% free")]
