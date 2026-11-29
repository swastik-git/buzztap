"""Run the checks and print the report."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from buzztap.clients.http import make_client
from buzztap.common.redaction import Redactor
from buzztap.config import Settings
from buzztap.doctor.checks import instagram, kuma, local, media, ping, providers, telegram
from buzztap.doctor.deps import DoctorDeps, Options
from buzztap.doctor.results import CheckResult, Status, fail, has_failures, render
from buzztap.storage.database import Database

log = logging.getLogger(__name__)

Check = Callable[[DoctorDeps], Awaitable[list[CheckResult]]]
CHECK_TIMEOUT_SEC = 60.0
DATABASE_GROUP = "db"
CHECKS: dict[str, Check] = {
    "config": local.check_config,
    "sources": local.check_sources,
    DATABASE_GROUP: local.check_database,
    "groq": providers.check_groq,
    "openrouter": providers.check_openrouter,
    "telegram": telegram.check_telegram,
    "ig": instagram.check_instagram,
    "ftp": media.check_media,
    "kuma": kuma.check_kuma,
}
GROUPS = tuple(CHECKS)


async def run_doctor(settings: Settings, options: Options) -> int:
    """Run every check and print the result.

    Args:
        settings: Loaded settings.
        options: Skips and optional probes.

    Returns:
        Process exit code: 0, or 1 if any check failed.

    Side effects:
        Creates the database if needed and pushes the Kuma "alive" monitor once.
    """
    database = Database(settings.DB_PATH)
    try:
        async with make_client(settings) as http:
            results = await run_checks(DoctorDeps(settings, database, http, options))
    finally:
        database.close()
    print(render(results, Redactor(settings.secret_values())))  # noqa: T201
    return 1 if has_failures(results) else 0


async def run_checks(deps: DoctorDeps) -> list[CheckResult]:
    """Run the selected checks and return results in report order."""
    # The database goes first: other checks need its tables.
    database = await _run_one(DATABASE_GROUP, deps)
    others = [g for g in GROUPS if g != DATABASE_GROUP]
    outcomes = await asyncio.gather(*(_run_one(g, deps) for g in others))
    grouped = {DATABASE_GROUP: database, **dict(zip(others, outcomes, strict=True))}
    results = [result for group in GROUPS for result in grouped[group]]
    if deps.options.llm_ping:
        results += await ping.check_llm_ping(deps)
    return results


async def _run_one(group: str, deps: DoctorDeps) -> list[CheckResult]:
    if group in deps.options.skip:
        return [CheckResult(group, Status.SKIP, "skipped with --skip")]
    try:
        return await asyncio.wait_for(CHECKS[group](deps), CHECK_TIMEOUT_SEC)
    except Exception as exc:  # one broken check must not hide the others
        log.debug("check crashed", exc_info=True)
        return [fail(group, f"{type(exc).__name__}: {exc}")]
