"""The optional n8n hand-off."""

import asyncio
import json

import httpx
import pytest
import respx

from buzztap.clients.n8n import WebhookHook
from buzztap.domain.drafting import Draft, DraftStatus, PostCopy

COPY = PostCopy("x text", "caption", ("#AI",), "title", "sub", "alt")
DRAFT = Draft(7, 1, COPY, "", "https://media.example/c.jpg", "m", DraftStatus.POSTED)
HOOK = "https://n8n.example/webhook/abc"


def hook(url=HOOK, secret="s3cret"):  # noqa: S107 - a test value
    async def go():
        async with httpx.AsyncClient() as http:
            await WebhookHook(http, url, secret).posted(DRAFT, "https://ig/p/1")

    asyncio.run(go())


@respx.mock
def test_posted_draft_is_sent_with_the_secret():
    route = respx.post(HOOK).respond(200)
    hook()
    request = route.calls[0].request
    assert request.headers["X-BuzzTap-Secret"] == "s3cret"
    body = json.loads(request.content)
    assert body["permalink"] == "https://ig/p/1" and body["draft_id"] == 7


@pytest.mark.parametrize("outcome", [httpx.Response(500), httpx.ConnectError("down")])
def test_webhook_failures_are_ignored(outcome):
    with respx.mock() as router:
        route = router.post(HOOK).mock(side_effect=[outcome])
        hook(secret="")
        assert route.call_count == 1


def test_no_webhook_configured():
    hook(url="")
