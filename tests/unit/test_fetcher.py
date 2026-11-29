import asyncio

import httpx
import respx

from buzztap.collector.fetcher import MAX_FEED_BYTES, FeedFetcher
from buzztap.collector.results import FetchStatus

URL = "https://feeds.example.com/rss"


def fetch(**headers):
    async def go():
        async with httpx.AsyncClient() as http:
            return await FeedFetcher(http, backoff=0).fetch(URL, **headers)

    return asyncio.run(go())


@respx.mock
def test_conditional_request():
    route = respx.get(URL).respond(304)
    result = fetch(etag='"abc"', last_modified="Mon, 30 Nov 2026 00:00:00 GMT")
    assert result.status is FetchStatus.NOT_MODIFIED
    sent = route.calls[0].request.headers
    assert sent["If-None-Match"] == '"abc"' and "If-Modified-Since" in sent


@respx.mock
def test_success_returns_cache_headers():
    respx.get(URL).respond(200, content=b"<rss/>", headers={"ETag": '"v2"'})
    result = fetch()
    assert (result.status, result.content, result.etag) == (FetchStatus.OK, b"<rss/>", '"v2"')


@respx.mock
def test_rate_limit_is_retried_then_reported():
    route = respx.get(URL).respond(429, headers={"Retry-After": "0"})
    result = fetch()
    assert (result.status, result.http, result.retry_after) == (FetchStatus.ERROR, "429", 0)
    assert route.call_count == 3


@respx.mock
def test_network_error_and_oversize():
    respx.get(URL).mock(side_effect=httpx.ConnectError("down"))
    assert fetch().http == "ConnectError"
    respx.get(URL).mock(return_value=httpx.Response(200, content=b"x" * (MAX_FEED_BYTES + 1)))
    assert fetch().http == "too large"
