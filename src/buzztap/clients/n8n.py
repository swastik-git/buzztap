"""Optional hand-off of posted drafts to an n8n webhook. BuzzTap never depends on it."""

import logging

import httpx

from buzztap.domain.drafting import Draft

log = logging.getLogger(__name__)

# A header name, not a secret.
SECRET_HEADER = "X-BuzzTap-Secret"  # noqa: S105


class WebhookHook:
    """Implements the publisher's `PostHook` interface: fire and forget."""

    def __init__(self, http: httpx.AsyncClient, url: str, secret: str) -> None:
        """An empty `url` disables the hook."""
        self._http = http
        self._url = url
        self._secret = secret

    async def posted(self, draft: Draft, permalink: str) -> None:
        """Send the post once; failures are logged and ignored."""
        if not self._url:
            return
        payload = {
            "draft_id": draft.id,
            "title": draft.copy.card_title,
            "x_text": draft.copy.x_text,
            "caption": draft.copy.ig_caption,
            "hashtags": list(draft.copy.hashtags),
            "image_url": draft.card_url,
            "permalink": permalink,
        }
        headers = {SECRET_HEADER: self._secret} if self._secret else {}
        try:
            response = await self._http.post(self._url, json=payload, headers=headers)
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            log.warning("n8n webhook failed: %s", type(exc).__name__)
            return
        if response.is_error:
            log.warning("n8n webhook rejected", extra={"http_status": response.status_code})
