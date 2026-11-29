"""Hostinger: FTPS login and the public media URL."""

import asyncio
import ftplib

import httpx

from buzztap.doctor.deps import DoctorDeps, missing_settings
from buzztap.doctor.results import CheckResult, fail, ok, warn

REQUIRED = ("HOSTINGER_FTP_HOST", "HOSTINGER_FTP_USER", "HOSTINGER_FTP_PASS", "MEDIA_BASE_URL")


async def check_media(deps: DoctorDeps) -> list[CheckResult]:
    """Log in over FTPS, then confirm the media host answers."""
    name = "hostinger ftp"
    if missing := missing_settings(name, deps.settings, *REQUIRED):
        return [missing]
    write = deps.options.ftp_write
    if write and deps.settings.DRY_RUN:
        return [fail(name, "--ftp-write is refused while DRY_RUN=true")]
    probe = deps.ftp_probe(deps.settings)
    try:
        detail = await asyncio.to_thread(probe.check, write=write)
    except ftplib.all_errors as exc:
        return [fail(name, f"{type(exc).__name__}: {exc}")]
    return [ok(name, detail), await _check_media_url(deps)]


async def _check_media_url(deps: DoctorDeps) -> CheckResult:
    try:
        response = await deps.http.head(deps.settings.MEDIA_BASE_URL)
    except httpx.HTTPError as exc:
        return warn("media url", f"cannot reach MEDIA_BASE_URL: {type(exc).__name__}")
    return ok("media url", f"host answers (HTTP {response.status_code})")
