"""Upload image cards to Hostinger over FTPS and confirm they are public."""

import asyncio
import contextlib
import ftplib
import logging
from collections.abc import Iterator
from pathlib import Path

import httpx

from buzztap.clients.ftp import FtpFactory, FtpTarget

log = logging.getLogger(__name__)

IMAGE_TYPE = "image/jpeg"


class UploadError(RuntimeError):
    """The card could not be uploaded or is not publicly readable."""


class MediaUploader:
    """Implements the drafter's `Uploader` interface."""

    def __init__(
        self,
        target: FtpTarget,
        base_url: str,
        http: httpx.AsyncClient,
        factory: FtpFactory = ftplib.FTP_TLS,
    ) -> None:
        """`base_url` is the public address of `target.directory`."""
        self._target = target
        self._base_url = base_url.rstrip("/")
        self._http = http
        self._factory = factory

    async def upload(self, local: Path, relative: str) -> str:
        """Upload a file and return its public URL.

        Args:
            local: File to send.
            relative: Path below the media folder, such as `2026/11/abc.jpg`.

        Returns:
            The URL, confirmed to serve a JPEG.

        Raises:
            UploadError: The upload failed or the URL does not serve the image.
        """
        try:
            await asyncio.to_thread(self._store, local, relative)
        except ftplib.all_errors as exc:
            raise UploadError(f"FTPS upload failed: {type(exc).__name__}: {exc}") from exc
        url = f"{self._base_url}/{relative}"
        try:
            response = await self._http.head(url)
        except httpx.HTTPError as exc:
            raise UploadError(f"cannot check the public URL: {type(exc).__name__}") from exc
        content_type = response.headers.get("Content-Type", "")
        if response.status_code != httpx.codes.OK or not content_type.startswith(IMAGE_TYPE):
            raise UploadError(
                f"public URL returned HTTP {response.status_code} ({content_type or 'no type'})"
            )
        return url

    async def delete(self, url: str) -> None:
        """Remove a card this uploader published.

        Args:
            url: A URL returned by `upload`. Anything outside the media folder is refused.

        Raises:
            UploadError: The URL is foreign or the file could not be removed.
        """
        prefix = f"{self._base_url}/"
        relative = url.removeprefix(prefix)
        if not url.startswith(prefix) or ".." in relative or not relative.endswith(".jpg"):
            raise UploadError("refusing to delete a file BuzzTap did not upload")
        try:
            await asyncio.to_thread(self._remove, relative)
        except ftplib.all_errors as exc:
            raise UploadError(f"FTPS delete failed: {type(exc).__name__}: {exc}") from exc

    @contextlib.contextmanager
    def _session(self) -> Iterator[ftplib.FTP_TLS]:
        """A secured FTPS session already in the media folder."""
        target = self._target
        ftp = self._factory(timeout=target.timeout)
        try:
            ftp.connect(target.host, target.port)
            ftp.login(target.user, target.password)
            ftp.prot_p()
            ftp.cwd(target.directory)
            yield ftp
        finally:
            ftp.close()

    def _remove(self, relative: str) -> None:
        with self._session() as ftp:
            try:
                ftp.delete(relative)
            except ftplib.error_perm as exc:
                if not str(exc).startswith("550"):  # 550: already gone
                    raise

    def _store(self, local: Path, relative: str) -> None:
        *folders, name = relative.split("/")
        with self._session() as ftp:
            for folder in folders:
                with contextlib.suppress(ftplib.error_perm):  # it already exists
                    ftp.mkd(folder)
                ftp.cwd(folder)
            with local.open("rb") as handle:
                ftp.storbinary(f"STOR {name}", handle)
