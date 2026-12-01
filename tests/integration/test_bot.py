"""The real python-telegram-bot application against a mocked Telegram API."""

import asyncio
import json
from urllib.parse import parse_qs

import httpx
import respx
from telegram import Update

from buzztap.telegram_bot.bot import MessageHandlers, build_bot, start_bot, stop_bot
from buzztap.telegram_bot.callbacks import Reaction
from tests.factories import NEWS_TOKEN

API = f"https://api.telegram.org/bot{NEWS_TOKEN}"
OWNER = 42


class FakeCommands:
    names = ("status", "quiet")

    def __init__(self):
        self.calls = []

    def handle(self, name, args=()):
        self.calls.append((name, list(args)))
        return f"<b>{name}</b>"


class FakeCallbacks:
    def __init__(self):
        self.data = []
        self.done = []

    def handle(self, data):
        self.data.append(data)

        async def followup():
            self.done.append(data)

        return Reaction("Saved", followup)


def ok(result):
    return httpx.Response(200, json={"ok": True, "result": result})


def mock_api(router):
    me = {"id": 1, "is_bot": True, "first_name": "BuzzTap", "username": "buzz_tap_bot"}
    router.post(f"{API}/getMe").mock(return_value=ok(me))
    router.post(f"{API}/deleteWebhook").mock(return_value=ok(True))
    router.post(f"{API}/getUpdates").mock(return_value=ok([]))
    message = {"message_id": 2, "date": 0, "chat": {"id": OWNER, "type": "private"}}
    router.post(f"{API}/sendMessage", name="send").mock(return_value=ok(message))
    router.post(f"{API}/answerCallbackQuery", name="answer").mock(return_value=ok(True))


def user(chat_id):
    return {"id": chat_id, "is_bot": False, "first_name": "u"}


def command(chat_id, text):
    return {
        "update_id": 1,
        "message": {
            "message_id": 1,
            "date": 0,
            "chat": {"id": chat_id, "type": "private"},
            "from": user(chat_id),
            "text": text,
            "entities": [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}],
        },
    }


def tap(chat_id, data):
    return {
        "update_id": 2,
        "callback_query": {
            "id": "c1",
            "from": user(chat_id),
            "chat_instance": "i",
            "data": data,
            "message": {"message_id": 3, "date": 0, "chat": {"id": chat_id, "type": "private"}},
        },
    }


def form(request) -> dict:
    body = request.content.decode()
    if body.startswith("{"):
        return json.loads(body)
    return {k: v[0] for k, v in parse_qs(body).items()}


def deliver(router, *updates, replies=None, visitors=None):
    commands, callbacks = FakeCommands(), FakeCallbacks()

    async def on_reply(message_id, text):
        if replies is not None:
            replies.append((message_id, text))

    async def on_visitor(user_id, name, username):
        if visitors is not None:
            visitors.append((user_id, name, username))

    async def go():
        handlers = MessageHandlers(on_reply, on_visitor)
        app = build_bot(NEWS_TOKEN, OWNER, commands, callbacks, handlers)
        await start_bot(app)
        for update in updates:
            await app.process_update(Update.de_json(update, app.bot))
        await stop_bot(app)

    asyncio.run(go())
    return commands, callbacks


def test_owner_commands_are_answered_in_html():
    with respx.mock(assert_all_called=False) as router:
        mock_api(router)
        commands, _ = deliver(router, command(OWNER, "/quiet off"))
        sent = form(router["send"].calls[0].request)
    assert commands.calls == [("quiet", ["off"])]
    assert sent["text"] == "<b>quiet</b>" and sent["parse_mode"] == "HTML"


def test_other_chats_are_ignored():
    with respx.mock(assert_all_called=False) as router:
        mock_api(router)
        commands, callbacks = deliver(router, command(7, "/status"), tap(7, "up:1"))
        assert router["send"].call_count == 0 and router["answer"].call_count == 0
    assert commands.calls == [] and callbacks.data == []


def test_other_people_are_reported_but_never_answered():
    visitors: list = []
    with respx.mock(assert_all_called=False) as router:
        mock_api(router)
        commands, _ = deliver(
            router,
            command(7, "/start"),
            reply(8, "hello", 55),
            command(OWNER, "/status"),
            visitors=visitors,
        )
        assert router["send"].call_count == 1  # only the owner's command
    assert [v[0] for v in visitors] == [7, 8] and commands.calls == [("status", [])]


def test_owner_button_taps_are_answered():
    with respx.mock(assert_all_called=False) as router:
        mock_api(router)
        _, callbacks = deliver(router, tap(OWNER, "up:1"))
        answer = form(router["answer"].calls[0].request)
    assert callbacks.data == ["up:1"] and answer["text"] == "Saved"
    assert callbacks.done == ["up:1"]


def reply(chat_id, text, to_message):
    message = command(chat_id, "x")["message"]
    del message["entities"]
    chat = {"id": chat_id, "type": "private"}
    message["text"] = text
    message["reply_to_message"] = {"message_id": to_message, "date": 0, "chat": chat}
    return {"update_id": 3, "message": message}


def test_owner_replies_reach_the_editor():
    replies: list = []
    with respx.mock(assert_all_called=False) as router:
        mock_api(router)
        deliver(router, reply(OWNER, "new text", 55), reply(7, "stranger", 55), replies=replies)
    assert replies == [(55, "new text")]


def test_stop_is_safe_when_never_started():
    async def go():
        handlers = MessageHandlers(None, None)
        app = build_bot(NEWS_TOKEN, OWNER, FakeCommands(), FakeCallbacks(), handlers)
        await stop_bot(app)

    asyncio.run(go())
