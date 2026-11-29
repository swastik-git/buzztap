"""Shared httpx client factory and retry with exponential backoff."""

import asyncio
import logging
from typing import Any

import httpx

from buzztap.config import Settings

log = logging.getLogger(__name__)

DEFAULT_ATTEMPTS = 3
DEFAULT_BACKOFF_SEC = 1.0
_MAX_RETRY_AFTER_SEC = 60.0


def make_client(settings: Settings) -> httpx.AsyncClient:
    """Build the HTTP client used for every plain HTTP call."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(settings.HTTP_TIMEOUT_SEC),
        headers={"User-Agent": settings.USER_AGENT},
        follow_redirects=True,
    )


def is_retryable(status: int) -> bool:
    """Rate limits and server errors are worth another try."""
    return status == httpx.codes.TOO_MANY_REQUESTS or status >= httpx.codes.INTERNAL_SERVER_ERROR


async def request_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    attempts: int = DEFAULT_ATTEMPTS,
    backoff: float = DEFAULT_BACKOFF_SEC,
    **kwargs: Any,
) -> httpx.Response:
    """Send a request, retrying network errors, 429 and 5xx.

    Use only for requests that are safe to repeat.

    Args:
        client: HTTP client.
        method: HTTP method.
        url: Target; it is never logged because it may contain a token.
        attempts: Total tries.
        backoff: Delay before the second try; it doubles after that.
        **kwargs: Passed to `client.request`.

    Returns:
        The first final response, or the last retryable one.

    Raises:
        httpx.TransportError: Every attempt failed at the network level.
    """
    for attempt in range(1, attempts):
        response: httpx.Response | None = None
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.TransportError as exc:
            log.debug("request failed: %s", type(exc).__name__, extra={"attempt": attempt})
        else:
            if not is_retryable(response.status_code):
                return response
        await asyncio.sleep(_delay(response, attempt, backoff))
    return await client.request(method, url, **kwargs)


def _delay(response: httpx.Response | None, attempt: int, backoff: float) -> float:
    if response is not None:
        retry_after = response.headers.get("Retry-After", "")
        if retry_after.isdigit():
            return min(float(retry_after), _MAX_RETRY_AFTER_SEC)
    return backoff * float(2 ** (attempt - 1))
