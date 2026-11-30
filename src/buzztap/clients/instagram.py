"""Instagram API with Instagram Login (build plan Section 10).

Errors say whether the outcome is certain: after a network failure during publishing the post may
or may not exist, and the caller must check before trying again.
"""

import logging
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)

GRAPH_URL = "https://graph.instagram.com"
DEFAULT_QUOTA = 50


class InstagramError(RuntimeError):
    """A call failed. `certain` is False when the request may still have taken effect."""

    def __init__(self, message: str, *, certain: bool = True) -> None:
        """Keep whether the failure is certain."""
        super().__init__(message)
        self.certain = certain


class _Id(BaseModel):
    id: str


class _Status(BaseModel):
    status_code: str


class _Permalink(BaseModel):
    permalink: str


class _QuotaConfig(BaseModel):
    quota_total: int = DEFAULT_QUOTA


class _Quota(BaseModel):
    quota_usage: int = 0
    config: _QuotaConfig = _QuotaConfig()


class _QuotaList(BaseModel):
    data: list[_Quota]


class Token(BaseModel):
    """A refreshed long-lived token."""

    access_token: str
    expires_in: int


class InstagramClient:
    """Implements the publisher's `Instagram` interface."""

    def __init__(
        self, http: httpx.AsyncClient, version: str, user_id: str, token: Callable[[], str]
    ) -> None:
        """`token` returns the current access token, so a refreshed one is used at once."""
        self._http = http
        self._base = f"{GRAPH_URL}/{version}"
        self._user = user_id
        self._token = token

    async def has_quota(self) -> bool:
        """True if the daily publishing limit is not used up."""
        reply = await self._call(
            "GET",
            f"{self._base}/{self._user}/content_publishing_limit",
            _QuotaList,
            fields="quota_usage,config",
        )
        return all(q.quota_usage < q.config.quota_total for q in reply.data)

    async def create_container(self, image_url: str, caption: str, alt_text: str) -> str:
        """Upload the post's content; nothing is visible yet."""
        reply = await self._call(
            "POST",
            f"{self._base}/{self._user}/media",
            _Id,
            image_url=image_url,
            caption=caption,
            alt_text=alt_text,
        )
        return reply.id

    async def container_status(self, container_id: str) -> str:
        """`IN_PROGRESS`, `FINISHED`, `PUBLISHED`, `ERROR` or `EXPIRED`."""
        reply = await self._call(
            "GET", f"{self._base}/{container_id}", _Status, fields="status_code"
        )
        return reply.status_code

    async def publish(self, container_id: str) -> str:
        """Make a finished container public and return the media id."""
        reply = await self._call(
            "POST", f"{self._base}/{self._user}/media_publish", _Id, creation_id=container_id
        )
        return reply.id

    async def permalink(self, media_id: str) -> str:
        """The public link of a post."""
        reply = await self._call("GET", f"{self._base}/{media_id}", _Permalink, fields="permalink")
        return reply.permalink

    async def refresh_token(self) -> Token:
        """Exchange the current long-lived token for a fresh one."""
        return await self._call(
            "GET", f"{GRAPH_URL}/refresh_access_token", Token, grant_type="ig_refresh_token"
        )

    async def _call[T: BaseModel](self, method: str, url: str, model: type[T], **params: str) -> T:
        # Never retried here: a repeated publish request could post twice.
        params["access_token"] = self._token()
        send: dict[str, Any] = {"params": params} if method == "GET" else {"data": params}
        try:
            response = await self._http.request(method, url, **send)
        except httpx.TransportError as exc:
            raise InstagramError(f"network error: {type(exc).__name__}", certain=False) from exc
        if response.status_code != httpx.codes.OK:
            certain = response.status_code < httpx.codes.INTERNAL_SERVER_ERROR
            raise InstagramError(_describe(response), certain=certain)
        try:
            return model.model_validate_json(response.content)
        except ValidationError as exc:
            raise InstagramError("unexpected reply", certain=False) from exc


def _describe(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
        detail = f", code {error.get('code', '?')}: {error.get('message', '')}"
    except (ValueError, AttributeError):
        detail = ""
    return f"HTTP {response.status_code}{detail}"[:300]
