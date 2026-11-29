"""What the checks need, injected so tests can replace any of it."""

from collections.abc import Callable
from dataclasses import dataclass, field

import httpx
from pydantic import SecretStr

from buzztap.clients.ftp import FtpsProbe, FtpTarget
from buzztap.config import Settings
from buzztap.doctor.results import CheckResult, fail
from buzztap.storage.database import Database


@dataclass(frozen=True)
class Options:
    """Command-line choices."""

    skip: frozenset[str] = frozenset()
    llm_ping: bool = False
    send_test: bool = False
    ftp_write: bool = False


def make_ftp_probe(settings: Settings) -> FtpsProbe:
    """Build the FTPS probe from settings."""
    return FtpsProbe(
        FtpTarget(
            host=settings.HOSTINGER_FTP_HOST,
            port=settings.HOSTINGER_FTP_PORT,
            user=settings.HOSTINGER_FTP_USER,
            password=settings.HOSTINGER_FTP_PASS.get_secret_value(),
            directory=settings.HOSTINGER_FTP_DIR,
            timeout=settings.HTTP_TIMEOUT_SEC,
        )
    )


@dataclass(frozen=True)
class DoctorDeps:
    """Everything a check may use."""

    settings: Settings
    database: Database
    http: httpx.AsyncClient
    options: Options = field(default_factory=Options)
    ftp_probe: Callable[[Settings], FtpsProbe] = make_ftp_probe


def missing_settings(name: str, settings: Settings, *fields: str) -> CheckResult | None:
    """Return a failure naming the empty settings, or None if all are set."""
    empty = []
    for field_name in fields:
        value = getattr(settings, field_name)
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if not value:
            empty.append(field_name)
    return fail(name, f"not set: {', '.join(empty)}") if empty else None
