import asyncio
import ftplib
from typing import ClassVar

import httpx
import pytest
import respx

from buzztap.clients.article import MAX_ARTICLE_BYTES, ArticleClient, is_public_url
from buzztap.clients.ftp import FtpTarget
from buzztap.clients.media import MediaUploader, UploadError

PUBLIC = ["93.184.216.34"]
PAGE = (
    "<html><body><article><h1>Title</h1>"
    + "<p>Notion added a voice feature that writes meeting notes for busy teams today.</p>" * 5
    + "</article></body></html>"
)


def public(host):
    return PUBLIC


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1", "fd00::1", "0.0.0.0"],  # noqa: S104
)
def test_private_addresses_are_refused(address):
    assert not is_public_url("http://example.com/x", lambda host: [address])


def test_url_checks():
    assert is_public_url("https://example.com/x", public)
    assert not is_public_url("https://example.com/x", lambda host: [*PUBLIC, "10.0.0.1"])
    assert not is_public_url("file:///etc/passwd", public)
    assert not is_public_url("https://", public)

    def failing(host):
        raise OSError("no such host")

    assert not is_public_url("https://nope.invalid", failing)


def read(url, resolve=public):
    async def go():
        async with httpx.AsyncClient() as http:
            return await ArticleClient(http, resolve).read(url)

    return asyncio.run(go())


@respx.mock
def test_reads_article_text():
    respx.get("https://pub.example/a").respond(200, html=PAGE)
    assert "voice feature" in read("https://pub.example/a")


@respx.mock
def test_redirect_to_a_private_address_is_not_followed():
    respx.get("https://pub.example/a").respond(302, headers={"Location": "http://meta.local/x"})
    inner = respx.get("http://meta.local/x").respond(200, html=PAGE)

    def resolve(host):
        return ["169.254.169.254"] if host == "meta.local" else PUBLIC

    assert read("https://pub.example/a", resolve) == ""
    assert not inner.called


@respx.mock
def test_public_redirects_are_followed_a_few_times():
    respx.get("https://pub.example/a").respond(301, headers={"Location": "/b"})
    respx.get("https://pub.example/b").respond(200, html=PAGE)
    assert read("https://pub.example/a")
    respx.get("https://pub.example/loop").respond(302, headers={"Location": "/loop"})
    assert read("https://pub.example/loop") == ""


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404, html=PAGE),
        httpx.Response(200, json={"a": 1}),
        httpx.Response(200, html="<p>" + "x" * MAX_ARTICLE_BYTES + "</p>"),
    ],
)
def test_unusable_pages(response):
    with respx.mock() as router:
        router.get("https://pub.example/a").mock(return_value=response)
        assert read("https://pub.example/a") == ""


def test_google_news_and_network_errors_give_no_text():
    assert read("https://news.google.com/rss/articles/abc") == ""
    with respx.mock() as router:
        router.get("https://pub.example/a").mock(side_effect=httpx.ConnectError("down"))
        assert read("https://pub.example/a") == ""


class FakeFtp:
    log: ClassVar[list[str]] = []

    def __init__(self, timeout):
        FakeFtp.log = []

    def mkd(self, name):
        FakeFtp.log.append(f"mkd {name}")
        if name == "2026":
            raise ftplib.error_perm("550 exists")

    def cwd(self, name):
        FakeFtp.log.append(f"cwd {name}")

    def storbinary(self, command, handle):
        FakeFtp.log.append(command)

    def connect(self, host, port): ...
    def login(self, user, password): ...
    def prot_p(self): ...
    def close(self): ...


def upload(tmp_path, factory=FakeFtp):
    card = tmp_path / "c.jpg"
    card.write_bytes(b"jpeg")

    async def go():
        async with httpx.AsyncClient() as http:
            target = FtpTarget("h", 21, "u", "p", "/media", 5)
            uploader = MediaUploader(target, "https://media.example/bt/", http, factory)
            return await uploader.upload(card, "2026/11/c.jpg")

    return asyncio.run(go())


@respx.mock
def test_upload_creates_folders_and_checks_the_url(tmp_path):
    head = respx.head("https://media.example/bt/2026/11/c.jpg").respond(
        200, headers={"Content-Type": "image/jpeg"}
    )
    assert upload(tmp_path) == "https://media.example/bt/2026/11/c.jpg"
    assert head.called
    assert FakeFtp.log == ["cwd /media", "mkd 2026", "cwd 2026", "mkd 11", "cwd 11", "STOR c.jpg"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404),
        httpx.Response(200, headers={"Content-Type": "text/html"}),
        httpx.ConnectError("down"),
    ],
)
def test_upload_fails_if_the_url_is_not_the_image(tmp_path, response):
    with respx.mock() as router:
        router.head(url__startswith="https://media.example").mock(side_effect=[response])
        with pytest.raises(UploadError):
            upload(tmp_path)


def test_upload_login_failure(tmp_path):
    class Refused(FakeFtp):
        def login(self, user, password):
            raise ftplib.error_perm("530")

    with pytest.raises(UploadError, match="530"):
        upload(tmp_path, Refused)
