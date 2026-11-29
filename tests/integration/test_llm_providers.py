"""The real wiring (SDK adapter, factory, database) against mocked provider APIs."""

import asyncio
import json

import httpx
import pytest
import respx

from buzztap.llm.errors import LLMUnavailableError
from buzztap.llm.factory import build_llm_client
from buzztap.storage.llm_usage import SqliteUsageStore
from tests.factories import make_settings

GROQ = "https://api.groq.com/openai/v1/chat/completions"
ROUTER = "https://openrouter.ai/api/v1/chat/completions"
GOOD = '{"items": []}'


class SilentAlerter:
    async def alert(self, key: str, text: str, *, silent: bool = False) -> bool:
        return True


def reply(content: str, usage: bool = True) -> httpx.Response:
    message = {"role": "assistant", "content": content}
    body: dict = {
        "id": "x",
        "object": "chat.completion",
        "created": 0,
        "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
    }
    if usage:
        body["usage"] = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    return httpx.Response(200, json=body)


def ask(settings, database):
    async def go():
        # One shared client: building a TLS context per provider is slow on Windows.
        async with httpx.AsyncClient() as http:
            store = SqliteUsageStore(database)
            llm = build_llm_client(settings, store, SilentAlerter(), http)
            try:
                return await llm.complete_json("eval", "system", "hello")
            finally:
                await llm.close()

    return asyncio.run(go())


def sent(route, index=0) -> dict:
    return json.loads(route.calls[index].request.content)


@respx.mock
def test_groq_request_shape_and_usage(settings, database):
    route = respx.post(GROQ).mock(return_value=reply(GOOD))
    assert ask(settings, database).model == "openai/gpt-oss-20b"
    assert sent(route)["response_format"] == {"type": "json_object"}
    assert sent(route)["reasoning_effort"] == "low"
    row = database.conn.execute("SELECT * FROM llm_usage").fetchone()
    assert (row["requests"], row["tokens_in"], row["tokens_out"]) == (1, 10, 5)


@pytest.mark.parametrize(
    "failure", [httpx.Response(429), httpx.Response(503), httpx.ReadTimeout("slow")]
)
def test_failures_fall_back_without_hidden_retries(settings, database, failure):
    with respx.mock() as router:
        route = router.post(GROQ).mock(side_effect=[failure, reply(GOOD)])
        assert ask(settings, database).model == "llama-3.3-70b-versatile"
        assert route.call_count == 2
        assert "reasoning_effort" not in sent(route, 1)


@respx.mock
def test_openrouter_retries_without_json_mode(tmp_path, database):
    settings = make_settings(tmp_path, GROQ_API_KEY="", OR_MODELS="a/b:free")
    rejected = httpx.Response(400, json={"error": {"message": "response_format not supported"}})
    route = respx.post(ROUTER).mock(side_effect=[rejected, reply(GOOD, usage=False)])
    assert ask(settings, database).provider == "openrouter"
    assert "response_format" not in sent(route, 1)
    assert database.conn.execute("SELECT tokens_in FROM llm_usage").fetchone()[0] > 0


@respx.mock
def test_other_bad_requests_are_failures(tmp_path, database):
    settings = make_settings(tmp_path, GROQ_API_KEY="", OR_MODELS="a/b:free")
    respx.post(ROUTER).respond(400, json={"error": {"message": "bad model"}})
    with pytest.raises(LLMUnavailableError, match="HTTP 400"):
        ask(settings, database)


def test_no_keys_at_all(tmp_path, database):
    settings = make_settings(tmp_path, GROQ_API_KEY="", OPENROUTER_API_KEY="")
    with pytest.raises(LLMUnavailableError, match="no provider"):
        ask(settings, database)
