import asyncio
from urllib.parse import parse_qs

import httpx
import pytest
import respx

from buzztap.clients.instagram import InstagramClient, InstagramError

BASE = "https://graph.instagram.com/v25.0"


def call(method, *args):
    async def go():
        async with httpx.AsyncClient() as http:
            client = InstagramClient(http, "v25.0", "17", lambda: "tok-123")
            return await getattr(client, method)(*args)

    return asyncio.run(go())


@pytest.mark.parametrize(("used", "allowed"), [(0, True), (49, True), (50, False)])
def test_quota(used, allowed):
    body = {"data": [{"quota_usage": used, "config": {"quota_total": 50}}]}
    with respx.mock() as router:
        router.get(url__startswith=f"{BASE}/17/content_publishing_limit").respond(200, json=body)
        assert call("has_quota") is allowed


@respx.mock
def test_publish_steps_send_the_token():
    create = respx.post(f"{BASE}/17/media").respond(200, json={"id": "c1"})
    respx.get(url__startswith=f"{BASE}/c1").respond(200, json={"status_code": "FINISHED"})
    publish = respx.post(f"{BASE}/17/media_publish").respond(200, json={"id": "m1"})
    respx.get(url__startswith=f"{BASE}/m1").respond(200, json={"permalink": "https://ig/p/1"})
    assert call("create_container", "https://m/x.jpg", "cap", "alt") == "c1"
    assert call("container_status", "c1") == "FINISHED"
    assert call("publish", "c1") == "m1"
    assert call("permalink", "m1") == "https://ig/p/1"
    sent = parse_qs(create.calls[0].request.content.decode())
    assert sent["access_token"] == ["tok-123"] and sent["image_url"] == ["https://m/x.jpg"]
    assert parse_qs(publish.calls[0].request.content.decode())["creation_id"] == ["c1"]


@respx.mock
def test_refresh_uses_the_unversioned_endpoint():
    route = respx.get(url__startswith="https://graph.instagram.com/refresh_access_token").respond(
        200, json={"access_token": "new", "expires_in": 5184000}
    )
    token = call("refresh_token")
    assert (token.access_token, token.expires_in) == ("new", 5184000)
    assert route.calls[0].request.url.params["grant_type"] == "ig_refresh_token"


@pytest.mark.parametrize(
    ("response", "certain", "text"),
    [
        (httpx.Response(400, json={"error": {"code": 9, "message": "bad"}}), True, "code 9"),
        (httpx.Response(500, text="oops"), False, "HTTP 500"),
        (httpx.Response(200, json={"nothing": 1}), False, "unexpected"),
        (httpx.ReadTimeout("slow"), False, "network"),
    ],
)
def test_failures_say_whether_they_are_certain(response, certain, text):
    with respx.mock() as router:
        route = router.post(f"{BASE}/17/media_publish").mock(side_effect=[response])
        with pytest.raises(InstagramError, match=text) as caught:
            call("publish", "c1")
        assert caught.value.certain is certain
        assert route.call_count == 1  # publishing is never retried
