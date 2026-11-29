"""Polite feed downloads: conditional requests, bounded size, retry on 429 and 5xx."""

import logging

import httpx

from buzztap.clients.http import DEFAULT_BACKOFF_SEC, request_with_retry
from buzztap.collector.results import FetchResult, FetchStatus

log = logging.getLogger(__name__)

MAX_FEED_BYTES = 5_000_000


class FeedFetcher:
    """Implements the collector's `Fetcher` interface."""

    def __init__(self, http: httpx.AsyncClient, backoff: float = DEFAULT_BACKOFF_SEC) -> None:
        """`http` carries the browser User-Agent and timeout."""
        self._http = http
        self._backoff = backoff

    async def fetch(self, url: str, etag: str = "", last_modified: str = "") -> FetchResult:
        """Download a feed.

        Args:
            url: Feed address.
            etag: `ETag` from the last successful fetch.
            last_modified: `Last-Modified` from the last successful fetch.

        Returns:
            The content, "not modified", or the error. Never raises for network problems.
        """
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        try:
            response = await request_with_retry(
                self._http, "GET", url, backoff=self._backoff, headers=headers
            )
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            return FetchResult(FetchStatus.ERROR, type(exc).__name__)
        return _to_result(response)


def _to_result(response: httpx.Response) -> FetchResult:
    status = str(response.status_code)
    if response.status_code == httpx.codes.NOT_MODIFIED:
        return FetchResult(FetchStatus.NOT_MODIFIED, status)
    if response.status_code != httpx.codes.OK:
        retry_after = response.headers.get("Retry-After", "")
        seconds = int(retry_after) if retry_after.isdigit() else None
        return FetchResult(FetchStatus.ERROR, status, retry_after=seconds)
    if len(response.content) > MAX_FEED_BYTES:
        return FetchResult(FetchStatus.ERROR, "too large")
    return FetchResult(
        FetchStatus.OK,
        status,
        content=response.content,
        etag=response.headers.get("ETag", ""),
        last_modified=response.headers.get("Last-Modified", ""),
    )
