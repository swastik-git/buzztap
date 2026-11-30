"""Read the text of a publisher's article.

Links come from feeds, so they are untrusted: only public web addresses are fetched (never the
server's own network or the cloud metadata service), redirects are checked one by one, and the
download is bounded.
"""

import asyncio
import ipaddress
import logging
import socket
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

import httpx
import trafilatura

log = logging.getLogger(__name__)

MAX_ARTICLE_BYTES = 2_000_000
MAX_REDIRECTS = 3
# Google News links open a script-only page, so there is no article text behind them.
NOT_ARTICLE_HOSTS = ("news.google.com", "trends.google.com")

Resolver = Callable[[str], list[str]]


def resolve_host(host: str) -> list[str]:
    """Return every address a host name points to."""
    return [str(info[4][0]) for info in socket.getaddrinfo(host, None)]


def is_public_url(url: str, resolve: Resolver = resolve_host) -> bool:
    """True for http(s) links whose every address is on the public internet."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        addresses = resolve(parts.hostname)
        return bool(addresses) and all(ipaddress.ip_address(a).is_global for a in addresses)
    except (OSError, ValueError):
        return False


class ArticleClient:
    """Implements the drafter's `ArticleReader` interface."""

    def __init__(self, http: httpx.AsyncClient, resolve: Resolver = resolve_host) -> None:
        """`http` must not follow redirects by itself for these requests."""
        self._http = http
        self._resolve = resolve

    async def read(self, url: str) -> str:
        """Return the article's text, or an empty string if it cannot be read safely."""
        if urlsplit(url).hostname in NOT_ARTICLE_HOSTS:
            return ""
        page = await self._download(url)
        if not page:
            return ""
        text = await asyncio.to_thread(trafilatura.extract, page, include_comments=False)
        return str(text or "").strip()

    async def _download(self, url: str) -> str:
        for _ in range(MAX_REDIRECTS + 1):
            if not await asyncio.to_thread(is_public_url, url, self._resolve):
                log.info("article link refused: not a public web address")
                return ""
            try:
                async with self._http.stream("GET", url, follow_redirects=False) as response:
                    if response.is_redirect:
                        url = urljoin(url, response.headers.get("Location", ""))
                        continue
                    return await _read_html(response)
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                log.info("article not fetched: %s", type(exc).__name__)
                return ""
        return ""


async def _read_html(response: httpx.Response) -> str:
    if response.status_code != httpx.codes.OK:
        return ""
    if "html" not in response.headers.get("Content-Type", ""):
        return ""
    body = bytearray()
    async for chunk in response.aiter_bytes():
        body.extend(chunk)
        if len(body) > MAX_ARTICLE_BYTES:
            return ""
    return body.decode(response.encoding or "utf-8", errors="replace")
