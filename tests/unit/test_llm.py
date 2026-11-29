"""LLM logic against fake providers."""

import asyncio

import pytest

from buzztap.llm.chain import build_chain
from buzztap.llm.client import LLMClient
from buzztap.llm.errors import (
    InvalidJSONError,
    LLMInputTooLargeError,
    LLMUnavailableError,
    ProviderError,
)
from buzztap.llm.json_reply import parse_json_object
from buzztap.llm.models import ChatReply, ModelRef
from buzztap.llm.quota import QuotaLimits, QuotaMonitor
from buzztap.llm.tokens import estimate_tokens
from buzztap.storage.llm_usage import SqliteUsageStore
from tests.factories import make_settings

GOOD = '{"items": []}'
FIRST = ModelRef("groq", "first")
SECOND = ModelRef("openrouter", "second")


class FakeAlerter:
    def __init__(self) -> None:
        self.alerts: dict[str, str] = {}

    async def alert(self, key: str, text: str, *, silent: bool = False) -> bool:
        self.alerts[key] = text
        return True


class FakeProvider:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list = []
        self.closed = False

    async def complete(self, request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ChatReply(reply, 10, 5)

    async def close(self) -> None:
        self.closed = True


def client(database, clock, groq=(), router=(), limit=1000):
    providers = {"groq": FakeProvider(*groq), "openrouter": FakeProvider(*router)}
    alerter = FakeAlerter()
    quota = QuotaMonitor(
        SqliteUsageStore(database), alerter, QuotaLimits(limit, 200_000, limit, 80), clock
    )
    llm = LLMClient(providers, lambda task: [FIRST, SECOND], quota, alerter)
    return llm, providers, alerter


def ask(llm, task="eval", user="hello"):
    return asyncio.run(llm.complete_json(task, "system", user))


def test_first_model_wins_and_usage_is_recorded(database, clock):
    llm, providers, _ = client(database, clock, groq=[GOOD])
    result = ask(llm)
    assert (result.data, result.model) == ({"items": []}, "first")
    assert providers["groq"].requests[0].temperature == 0.2
    totals = SqliteUsageStore(database).totals("2026-12-01", "groq")
    assert (totals.requests, totals.tokens) == (1, 15)


def test_draft_is_warmer(database, clock):
    llm, providers, _ = client(database, clock, groq=[GOOD])
    ask(llm, task="draft")
    assert providers["groq"].requests[0].temperature == 0.7


def test_provider_error_moves_on(database, clock):
    llm, _, alerter = client(database, clock, groq=[ProviderError("HTTP 429", 429)], router=[GOOD])
    assert ask(llm).model == "second"
    assert alerter.alerts == {}


def test_rejected_key_is_alerted(database, clock):
    llm, _, alerter = client(database, clock, groq=[ProviderError("HTTP 401", 401)], router=[GOOD])
    ask(llm)
    assert "llm_auth_groq" in alerter.alerts


def test_invalid_json_gets_one_repair_retry(database, clock):
    llm, providers, _ = client(database, clock, groq=["not json", GOOD])
    assert ask(llm).model == "first"
    repair = providers["groq"].requests[1].messages
    assert [m.role for m in repair] == ["system", "user", "assistant", "user"]


def test_invalid_twice_moves_on(database, clock):
    llm, providers, _ = client(database, clock, groq=["no", "[1]"], router=[GOOD])
    assert ask(llm).model == "second"
    assert len(providers["groq"].requests) == 2


def test_all_models_fail(database, clock):
    error = ProviderError("HTTP 500", 500)
    llm, _, alerter = client(database, clock, groq=[error], router=[error])
    with pytest.raises(LLMUnavailableError):
        ask(llm)
    assert "all LLM models failed" in alerter.alerts["llm_all_failed"]


def test_oversized_input_is_refused_before_any_request(database, clock):
    llm, providers, _ = client(database, clock)
    with pytest.raises(LLMInputTooLargeError):
        ask(llm, user="word " * 20_000)
    assert providers["groq"].requests == []


def test_close_closes_providers(database, clock):
    llm, providers, _ = client(database, clock)
    asyncio.run(llm.close())
    assert all(p.closed for p in providers.values())


def test_groq_quota_warns_at_80_percent(database, clock):
    llm, _, alerter = client(database, clock, groq=[GOOD] * 4, limit=5)
    for _ in range(3):
        ask(llm)
    assert alerter.alerts == {}
    ask(llm)
    assert "4 of 5 daily requests" in alerter.alerts["llm_quota_first_requests"]


def test_openrouter_quota_is_per_account(database, clock):
    alerter = FakeAlerter()
    limits = QuotaLimits(100, 1000, 2, 80)
    quota = QuotaMonitor(SqliteUsageStore(database), alerter, limits, clock)

    async def two_models():
        await quota.record(ModelRef("openrouter", "a"), ChatReply("", 1, 1))
        await quota.record(ModelRef("openrouter", "b"), ChatReply("", 1, 1))

    asyncio.run(two_models())
    assert list(alerter.alerts) == ["llm_quota_openrouter_requests"]


def test_chain_order_and_missing_providers(tmp_path):
    settings = make_settings(tmp_path, OR_MODELS="a/b:free")
    chain = build_chain(settings, "draft", {"groq", "openrouter"})
    expected = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "a/b:free"]
    assert [m.model for m in chain] == expected
    assert build_chain(settings, "eval", {"openrouter"}) == [ModelRef("openrouter", "a/b:free")]


@pytest.mark.parametrize("text", [GOOD, f"```json\n{GOOD}\n```", f"  {GOOD}  "])
def test_json_replies(text):
    assert parse_json_object(text) == {"items": []}


@pytest.mark.parametrize("text", ["", "hello", "[1, 2]", "3"])
def test_bad_json_replies(text):
    with pytest.raises(InvalidJSONError):
        parse_json_object(text)


def test_token_estimate_costs_more_for_other_scripts():
    assert estimate_tokens("नमस्ते" * 10) > estimate_tokens("namast" * 10)
