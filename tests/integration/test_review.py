import asyncio
from datetime import timedelta

import pytest

from buzztap.maintenance.review import FeedReview, suggestions
from buzztap.sources.holder import SourcesHolder
from buzztap.storage.maintenance import QueryResult, SqliteMaintenanceStore
from tests.factories import SOURCES_PATH
from tests.news_factory import add_story


class FakeSender:
    def __init__(self):
        self.sent: list[tuple[str, bool]] = []

    async def send_message(self, chat_id, text, *, silent=False):
        self.sent.append((text, silent))
        return True


@pytest.fixture(scope="module")
def sources():
    holder = SourcesHolder(SOURCES_PATH)
    holder.load()
    return holder


def test_review_rules(sources):
    queries = sources.current.config.rss_queries
    results = [
        QueryResult("q01", 100, 10, 1),
        QueryResult("q02", 100, 4, 1),
        QueryResult("q03", 10, 5, 0),
        QueryResult("q11", 10, 5, 2),
    ]
    lines = "\n".join(suggestions(queries, results))
    assert "q01:" not in lines
    assert "q02: consider turning off (4 of 100" in lines
    assert "q03: consider turning off (no approved post)" in lines
    assert "q11: promote to P1" in lines


def test_review_before_any_post_only_uses_the_digest_rate(sources):
    results = [QueryResult("q01", 10, 5, 0)]
    lines = suggestions(sources.current.config.rss_queries[:1], results)
    assert lines == []


def test_review_is_sent_to_ops(database, clock, sources):
    add_story(database, clock, "One", query_id="q01")
    sender = FakeSender()
    store = SqliteMaintenanceStore(database)
    assert store.query_results(clock() - timedelta(days=1)) == [QueryResult("q01", 1, 0, 0)]
    text = asyncio.run(FeedReview(sources, store, sender, "42", clock).run())
    assert "q01: consider turning off" in text and sender.sent[0][1] is True
    clock.advance(days=30)
    quiet = asyncio.run(FeedReview(sources, store, sender, "42", clock).run())
    assert "earning its place" in quiet
