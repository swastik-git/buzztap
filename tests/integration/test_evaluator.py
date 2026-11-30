"""The evaluator with real storage and a fake model."""

import asyncio
import json

from buzztap.domain.news import NewsStatus
from buzztap.evaluator.service import Evaluator
from buzztap.llm.client import MAX_CALL_TOKENS
from buzztap.llm.errors import LLMUnavailableError
from buzztap.llm.models import LLMResult
from buzztap.sources.holder import SourcesHolder
from buzztap.storage.evaluations import SqliteEvaluationStore
from tests.factories import SOURCES_PATH
from tests.news_factory import add_story, status_of

URL = "https://status.example.com/api/push/eval1"


class FakePusher:
    def __init__(self):
        self.pushed: list[str] = []

    async def push(self, push_url, *, status="up", msg="OK", ping_ms=None):
        self.pushed.append(push_url)
        return True


class FakeModel:
    """Answers with the verdict made by `judge` for every item in the prompt."""

    def __init__(self, judge=None, error=None):
        self.judge = judge or (lambda item: {"u": 80, "c": 70, "p": "BOTH", "cat": "C1"})
        self.error = error
        self.calls: list[dict] = []

    async def complete_json(self, task, system, user, *, max_tokens=0):
        items = json.loads(user.split("ITEMS: ")[1])
        self.calls.append({"task": task, "items": items, "max_tokens": max_tokens})
        if self.error:
            raise self.error
        verdicts = [{"i": item["i"], **self.judge(item)} for item in items]
        return LLMResult({"items": verdicts}, "groq", "fake-model")


def evaluator(database, clock, model, max_tokens=MAX_CALL_TOKENS):
    sources = SourcesHolder(SOURCES_PATH)
    sources.load()
    pusher = FakePusher()
    service = Evaluator(
        sources,
        SqliteEvaluationStore(database, clock),
        model,
        pusher,
        URL,
        max_call_tokens=max_tokens,
    )
    return service, pusher


def row(database, news_id):
    return database.conn.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()


def test_scores_and_saves_the_best_batch_first(database, clock):
    ids = [add_story(database, clock, f"Story {n}", rule_score=n) for n in range(30)]
    model = FakeModel()
    service, pusher = evaluator(database, clock, model)
    report = asyncio.run(service.run())
    assert (report.sent, report.scored, report.risky, report.model) == (20, 20, 0, "fake-model")
    assert [i["i"] for i in model.calls[0]["items"]] == ids[::-1][:20]
    assert model.calls[0]["task"] == "eval" and model.calls[0]["max_tokens"] == 3000
    best = row(database, ids[-1])
    assert (best["status"], best["usefulness"], best["platform"]) == ("SCORED", 80, "BOTH")
    assert best["final_score"] == 68 and best["ai_score"] == 78 and best["category"] == "C1"
    assert status_of(database, ids[0]) == NewsStatus.NEW
    assert pusher.pushed == [URL]


def test_risk_flags_skip_or_warn(database, clock):
    risky = add_story(database, clock, "Real tragedy")
    warned = add_story(database, clock, "Political AI rule")
    flags = {risky: ["death"], warned: ["politics"]}
    model = FakeModel(lambda item: {"u": 90, "c": 90, "r": flags[item["i"]]})
    report = asyncio.run(evaluator(database, clock, model)[0].run())
    assert (report.scored, report.risky) == (1, 1)
    assert status_of(database, risky) == "SKIPPED_RISK"
    assert json.loads(row(database, warned)["risk_flags"]) == ["politics"]


def test_stories_without_a_verdict_stay_new(database, clock):
    first = add_story(database, clock, "One")
    second = add_story(database, clock, "Two")

    class Partial(FakeModel):
        async def complete_json(self, task, system, user, *, max_tokens=0):
            return LLMResult({"items": [{"i": first, "u": 50, "c": 50}]}, "groq", "m")

    asyncio.run(evaluator(database, clock, Partial())[0].run())
    assert (status_of(database, first), status_of(database, second)) == ("SCORED", "NEW")


def test_model_failure_leaves_stories_new_and_pushes_nothing(database, clock):
    news_id = add_story(database, clock, "One")
    service, pusher = evaluator(database, clock, FakeModel(error=LLMUnavailableError("down")))
    report = asyncio.run(service.run())
    assert not report.succeeded and report.error == "down"
    assert status_of(database, news_id) == "NEW" and pusher.pushed == []


def test_useless_reply_is_a_failure(database, clock):
    add_story(database, clock, "One")

    class Nonsense(FakeModel):
        async def complete_json(self, task, system, user, *, max_tokens=0):
            return LLMResult({"answer": 1}, "groq", "m")

    service, pusher = evaluator(database, clock, Nonsense())
    assert asyncio.run(service.run()).error == "no usable verdicts"
    assert pusher.pushed == []


def test_nothing_to_do_is_a_success(database, clock):
    model = FakeModel()
    service, pusher = evaluator(database, clock, model)
    report = asyncio.run(service.run())
    assert report.succeeded and report.sent == 0 and model.calls == []
    assert pusher.pushed == [URL]


def test_batch_shrinks_to_fit_the_token_budget(database, clock):
    for n in range(20):
        add_story(database, clock, f"{n} " + "long headline " * 30)
    model = FakeModel()
    asyncio.run(evaluator(database, clock, model, max_tokens=4000)[0].run())
    assert 0 < len(model.calls[0]["items"]) < 20


def test_a_story_that_expired_meanwhile_keeps_its_status(database, clock):
    news_id = add_story(database, clock, "One")

    class Slow(FakeModel):
        async def complete_json(self, task, system, user, *, max_tokens=0):
            database.conn.execute("UPDATE news SET status = 'EXPIRED'")
            return await super().complete_json(task, system, user, max_tokens=max_tokens)

    asyncio.run(evaluator(database, clock, Slow())[0].run())
    assert status_of(database, news_id) == "EXPIRED"
