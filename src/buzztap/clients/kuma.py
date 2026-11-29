"""Uptime Kuma push monitors."""

import logging
from urllib.parse import urlencode, urlsplit, urlunsplit

import httpx

from buzztap.clients.http import DEFAULT_BACKOFF_SEC, request_with_retry

log = logging.getLogger(__name__)

PUSH_PATH = "/api/push/"
_PUSH_ATTEMPTS = 2


def build_push_url(
    base: str, status: str = "up", msg: str = "OK", ping_ms: int | None = None
) -> str:
    """Replace any query on a push URL (the Kuma UI copies one) with ours."""
    parts = urlsplit(base.strip())
    query = urlencode({"status": status, "msg": msg, "ping": "" if ping_ms is None else ping_ms})
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


class KumaClient:
    """Sends heartbeats."""

    def __init__(self, http: httpx.AsyncClient, backoff: float = DEFAULT_BACKOFF_SEC) -> None:
        """Use `http`; `backoff` is the delay before the single retry."""
        self._http = http
        self._backoff = backoff

    async def push(
        self, push_url: str, *, status: str = "up", msg: str = "OK", ping_ms: int | None = None
    ) -> bool:
        """Push one heartbeat.

        Args:
            push_url: Monitor URL; an empty string skips the push.
            status: `up` or `down`.
            msg: Short reason shown in Kuma.
            ping_ms: Optional duration shown as response time.

        Returns:
            True if Kuma accepted it. Never raises: monitoring must not break the app.
        """
        if not push_url:
            log.debug("kuma push skipped: no URL configured")
            return False
        try:
            response = await request_with_retry(
                self._http,
                "GET",
                build_push_url(push_url, status, msg, ping_ms),
                attempts=_PUSH_ATTEMPTS,
                backoff=self._backoff,
            )
            accepted = response.status_code == httpx.codes.OK and response.json().get("ok") is True
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, AttributeError) as exc:
            log.warning("kuma push failed: %s", type(exc).__name__)
            return False
        if not accepted:
            log.warning("kuma rejected the push", extra={"http_status": response.status_code})
        return accepted
