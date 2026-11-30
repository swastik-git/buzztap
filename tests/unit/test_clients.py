import asyncio
import ftplib
import json

import httpx
import pytest
import respx

from buzztap.clients.ftp import FtpsProbe, FtpTarget
from buzztap.clients.http import make_client, request_with_retry
from buzztap.clients.kuma import KumaClient, build_push_url
from buzztap.clients.telegram import TelegramClient, TelegramError
from tests.factories import ALIVE_URL, KUMA, OPS_TOKEN

BOT = f"https://api.telegram.org/bot{OPS_TOKEN}"
URL = "https://api.example.com/thing"


def run(action):
    async def go():
        async with httpx.AsyncClient() as http:
            return await action(http)

    return asyncio.run(go())


def get(http):
    return request_with_retry(http, "GET", URL, backoff=0)


def test_client_uses_settings(settings):
    async def go():
        async with make_client(settings) as client:
            return client.timeout.read, client.headers["User-Agent"]

    assert asyncio.run(go()) == (10, settings.USER_AGENT)


@respx.mock
def test_retries_rate_limits_and_network_errors():
    route = respx.get(URL).mock(
        side_effect=[httpx.Response(429), httpx.ConnectError("x"), httpx.Response(200)]
    )
    assert run(get).status_code == 200
    assert route.call_count == 3


@respx.mock
def test_client_errors_are_not_retried():
    route = respx.get(URL).respond(404)
    assert run(get).status_code == 404
    assert route.call_count == 1


@respx.mock
def test_returns_the_last_failure():
    route = respx.get(URL).respond(503, headers={"Retry-After": "0"})
    assert run(get).status_code == 503
    assert route.call_count == 3


@respx.mock
def test_raises_the_last_network_error():
    respx.get(URL).mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(httpx.ConnectError):
        run(get)


@respx.mock
def test_telegram_send_escapes_html():
    route = respx.post(f"{BOT}/sendMessage").respond(200, json={"ok": True})
    sent = run(lambda http: TelegramClient(http, OPS_TOKEN).send_message("42", "a <b>"))
    body = json.loads(route.calls[0].request.content)
    assert sent and body["text"] == "a &lt;b&gt;" and body["chat_id"] == "42"


@pytest.mark.parametrize("outcome", [httpx.Response(400), httpx.ConnectError("down")])
def test_telegram_send_never_raises_or_retries(outcome):
    with respx.mock() as router:
        route = router.post(f"{BOT}/sendMessage").mock(side_effect=[outcome])
        assert run(lambda http: TelegramClient(http, OPS_TOKEN).send_message("42", "x")) is False
        assert route.call_count == 1


def test_unconfigured_telegram_sends_nothing():
    assert run(lambda http: TelegramClient(http, "").send_message("42", "x")) is False


@respx.mock
def test_telegram_lookups():
    respx.get(f"{BOT}/getMe").respond(200, json={"result": {"username": "OpsBot"}})
    respx.get(url__startswith=f"{BOT}/getChat").respond(400)
    assert run(lambda http: TelegramClient(http, OPS_TOKEN).bot_username()) == "OpsBot"
    assert run(lambda http: TelegramClient(http, OPS_TOKEN).can_reach_chat("42")) is False


@pytest.mark.parametrize(
    "response", [httpx.Response(401), httpx.Response(200, json={"unexpected": 1})]
)
def test_telegram_rejects_bad_replies(response):
    with respx.mock() as router:
        router.get(f"{BOT}/getMe").mock(return_value=response)
        with pytest.raises(TelegramError):
            run(lambda http: TelegramClient(http, OPS_TOKEN).bot_username())


def test_push_url_replaces_the_copied_query():
    url = build_push_url(ALIVE_URL, "down", "db failed", 12)
    assert url.endswith("/api/push/alive123?status=down&msg=db+failed&ping=12")


def push(url=ALIVE_URL):
    return run(lambda http: KumaClient(http, backoff=0).push(url))


@respx.mock
def test_kuma_push_accepted():
    respx.get(url__startswith=KUMA).respond(200, json={"ok": True})
    assert push() is True


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404, json={"ok": False}),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=[1]),
    ],
)
def test_kuma_push_rejections(response):
    with respx.mock() as router:
        router.get(url__startswith=KUMA).mock(return_value=response)
        assert push() is False


@respx.mock
def test_kuma_push_retries_once_and_never_raises():
    route = respx.get(url__startswith=KUMA).mock(side_effect=httpx.ConnectTimeout("slow"))
    assert push() is False
    assert route.call_count == 2


def test_kuma_without_url_skips():
    assert push("") is False


class FakeFtp:
    def __init__(self, timeout: float) -> None:
        self.calls: list[str] = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append(name)


def probe(factory=FakeFtp):
    return FtpsProbe(FtpTarget("h", 21, "u", "p", "/d", 5), factory)


@pytest.mark.parametrize(
    ("write", "expected"),
    [
        (False, ["connect", "login", "prot_p", "cwd", "close"]),
        (True, ["connect", "login", "prot_p", "cwd", "storbinary", "delete", "close"]),
    ],
)
def test_ftp_probe_steps(write, expected):
    made: list[FakeFtp] = []

    def factory(timeout):
        made.append(FakeFtp(timeout))
        return made[0]

    probe(factory).check(write=write)
    assert made[0].calls == expected


def test_ftp_probe_closes_after_an_error():
    closed = []

    class Failing(FakeFtp):
        def connect(self, host, port):
            raise ftplib.error_perm("530")

        def close(self):
            closed.append(True)

    with pytest.raises(ftplib.error_perm):
        probe(Failing).check()
    assert closed == [True]


@respx.mock
def test_telegram_html_with_buttons():
    route = respx.post(f"{BOT}/sendMessage").respond(200, json={"ok": True})
    keyboard = {"inline_keyboard": [[{"text": "x", "callback_data": "up:1"}]]}

    def send(http):
        return TelegramClient(http, OPS_TOKEN).send_html("42", "<b>hi</b>", keyboard)

    assert run(send) is True
    body = json.loads(route.calls[0].request.content)
    assert body["text"] == "<b>hi</b>" and body["reply_markup"] == keyboard


def test_telegram_html_too_long_is_not_sent():
    def send(http):
        return TelegramClient(http, OPS_TOKEN).send_html("42", "x" * 100_000)

    assert run(send) is False


def test_telegram_photo_and_prompt(tmp_path):
    card = tmp_path / "c.jpg"
    card.write_bytes(b"jpeg")
    with respx.mock() as router:
        photo = router.post(f"{BOT}/sendPhoto").mock(
            side_effect=[httpx.Response(200), httpx.Response(400), httpx.ConnectError("x")]
        )
        router.post(f"{BOT}/sendMessage").mock(
            side_effect=[
                httpx.Response(200, json={"ok": True, "result": {"message_id": 9}}),
                httpx.Response(500),
            ]
        )

        def send(path):
            return run(lambda http: TelegramClient(http, OPS_TOKEN).send_photo("42", path, "c"))

        assert [send(card), send(card), send(card)] == [True, False, False]
        assert send(tmp_path / "missing.jpg") is False
        assert photo.call_count == 3

        def prompt():
            return run(lambda http: TelegramClient(http, OPS_TOKEN).send_prompt("42", "?"))

        assert (prompt(), prompt()) == (9, None)


def test_unconfigured_telegram_has_no_photo_or_prompt(tmp_path):
    assert run(lambda http: TelegramClient(http, "").send_photo("42", tmp_path)) is False
    assert run(lambda http: TelegramClient(http, "").send_prompt("42", "?")) is None
