"""Explicit FTPS access to the Hostinger media folder."""

import ftplib
import io
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from buzztap.config import Settings


@dataclass(frozen=True)
class FtpTarget:
    """Where and how to log in."""

    host: str
    port: int
    user: str
    password: str
    directory: str
    timeout: float

    @classmethod
    def from_settings(cls, settings: Settings) -> "FtpTarget":
        """Where and how to log in to the media folder."""
        return cls(
            host=settings.HOSTINGER_FTP_HOST,
            port=settings.HOSTINGER_FTP_PORT,
            user=settings.HOSTINGER_FTP_USER,
            password=settings.HOSTINGER_FTP_PASS.get_secret_value(),
            directory=settings.HOSTINGER_FTP_DIR,
            timeout=settings.HTTP_TIMEOUT_SEC,
        )


FtpFactory = Callable[..., ftplib.FTP_TLS]


class FtpsProbe:
    """Checks that the media folder is reachable, and optionally writable."""

    def __init__(self, target: FtpTarget, factory: FtpFactory = ftplib.FTP_TLS) -> None:
        """`factory` is replaceable so tests need no server."""
        self._target = target
        self._factory = factory

    def check(self, *, write: bool = False) -> str:
        """Log in, open the folder and optionally write and delete a test file.

        Blocking: call it from a worker thread.

        Args:
            write: Also upload and remove a small file.

        Returns:
            A short description of what succeeded.

        Raises:
            ftplib.Error, OSError, EOFError: Any step failed (see `ftplib.all_errors`).
        """
        target = self._target
        ftp = self._factory(timeout=target.timeout)
        try:
            ftp.connect(target.host, target.port)
            ftp.login(target.user, target.password)  # secures the control channel first
            ftp.prot_p()
            ftp.cwd(target.directory)
            if not write:
                return "FTPS login ok, directory reachable"
            name = f".doctor-{uuid.uuid4().hex}.txt"
            ftp.storbinary(f"STOR {name}", io.BytesIO(b"buzztap doctor"))
            ftp.delete(name)
            return "FTPS login ok; test file written and deleted"
        finally:
            ftp.close()
