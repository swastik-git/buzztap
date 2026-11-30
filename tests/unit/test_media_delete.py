"""Deleting uploaded cards."""

import asyncio
import ftplib

import httpx
import pytest

from buzztap.clients.ftp import FtpTarget
from buzztap.clients.media import MediaUploader, UploadError


def delete(url, error=None):
    deleted: list[str] = []

    class Ftp:
        def __init__(self, timeout): ...
        def connect(self, host, port): ...
        def login(self, user, password): ...
        def prot_p(self): ...
        def cwd(self, name): ...
        def close(self): ...
        def delete(self, name):
            if error:
                raise error
            deleted.append(name)

    async def go():
        async with httpx.AsyncClient() as http:
            target = FtpTarget("h", 21, "u", "p", "/media", 5)
            await MediaUploader(target, "https://media.example/bt", http, Ftp).delete(url)

    asyncio.run(go())
    return deleted


def test_deletes_its_own_card():
    assert delete("https://media.example/bt/2026/11/a.jpg") == ["2026/11/a.jpg"]


@pytest.mark.parametrize(
    "url",
    [
        "https://other.example/bt/a.jpg",
        "https://media.example/bt/../index.jpg",
        "https://media.example/bt/index.html",
    ],
)
def test_never_deletes_other_files(url):
    with pytest.raises(UploadError, match="did not upload"):
        delete(url)


def test_missing_file_is_fine_other_errors_are_not():
    delete("https://media.example/bt/a.jpg", ftplib.error_perm("550 no such file"))
    with pytest.raises(UploadError):
        delete("https://media.example/bt/a.jpg", ftplib.error_perm("553 denied"))
