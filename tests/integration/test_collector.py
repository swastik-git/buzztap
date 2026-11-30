"""The real collector and SQLite, with fixture feeds instead of the network."""

import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest

from buzztap.collector.expiry import ExpiryJob
from buzztap.collector.factory import collector_config
from buzztap.collector.results import FetchResult, FetchStatus
from buzztap.collector.service import CollectorService, CollectorStores
from buzztap.sources.holder import SourcesHolder
from buzztap.storage.feed_state import SqliteFeedStateStore
from buzztap.storage.feed_stats import SqliteFeedStatsStore
from buzztap.storage.news import SqliteNewsStore
from tests.factories import FIXTURES, KUMA, SOURCES_PATH, make_settings

NEWS = FetchResult(FetchStatus.OK, "200", (FIXTURES / "google_news.xml").read_bytes(), '"v1"')
TRENDS = FetchResult(FetchStatus.OK, "200", (FIXTURES / "trends.xml").read_bytes())
EMPTY = FetchResult(
    FetchStatus.OK, "200", b'<rss version="2.0"><channel><title>x</title></channel></rss>'
)
COLLECTOR_URL = f"{KUMA}/api/push/collector1"
FEED_URL = f"{KUMA}/api/push/feed1"


class FakeFetcher:
    def __init__(self, answer):
        self.answer = answer
        self.calls: list[tuple[str, str]] = []

    async def fetch(self, url, etag="", last_modified=""):
        self.calls.append((url, etag))
        return self.answer(url)


class FakePusher:
    def __init__(self):
        self.pushed: list[str] = []

    async def push(self, push_url, *, status="up", msg="OK", ping_ms=None):
        self.pushed.append(push_url)
        return True


def fixtures(url: str) -> FetchResult:
    if "trends.google" in url:
        return TRENDS
    return NEWS if "news.google" in url else EMPTY


@pytest.fixture
def build(tmp_path, database, clock):
    settings = make_settings(tmp_path, KUMA_PUSH_COLLECTOR=COLLECTOR_URL, KUMA_PUSH_FEED=FEED_URL)
    sources = SourcesHolder(SOURCES_PATH)
    sources.load()
    waits: list[float] = []

    async def sleep(seconds):
        waits.append(seconds)

    def factory(answer=fixtures, **item_settings):
        config = collector_config(settings)
        config = replace(config, items=replace(config.items, **item_settings))
        stores = CollectorStores(
            SqliteNewsStore(database),
            SqliteFeedStateStore(database),
            SqliteFeedStatsStore(database),
        )
        fetcher, pusher = FakeFetcher(answer), FakePusher()
        service = CollectorService(
            sources, fetcher, stores, pusher, config, sleep=sleep, clock=clock
        )
        return service, fetcher, pusher, waits

    return factory


def rows(database, where="1"):
    # Test-only conditions written below, never input.
    sql = f"SELECT * FROM news WHERE {where} ORDER BY id"  # noqa: S608
    return database.conn.execute(sql).fetchall()


def test_first_run_stores_items_with_query_ids(build, database):
    service, fetcher, pusher, waits = build()
    report = asyncio.run(service.run())
    assert (report.due, report.failed, len(fetcher.calls)) == (33, 0, 33)
    assert waits == [7.0] * 32  # polite spacing between requests
    stored = {r["title"]: r for r in rows(database)}
    excel = stored["ChatGPT rolls out a new feature for Excel users"]
    assert (excel["query_id"], excel["status"], excel["source_tier"]) == ("q01", "NEW", "tier1")
    assert excel["rule_score"] > 60 and excel["credibility"] == 100 and excel["novelty"] == 100
    assert stored["Bitcoin traders ask ChatGPT for stock tips"]["status"] == "SKIPPED_RISK"
    assert "Ten gardening ideas for winter" not in stored
    assert stored["Sarvam launches a Hindi voice assistant"]["india_angle"] == 1
    assert pusher.pushed == [COLLECTOR_URL, FEED_URL]


def test_trends_filter_and_cross_region_tag(build, database):
    service, *_ = build()
    asyncio.run(service.run())
    trends = rows(database, "query_id LIKE 'trends%'")
    # The small and off-niche trends are left out; US and IN share one row.
    assert [(r["title"], r["query_id"], r["india_angle"]) for r in trends] == [
        ("gemini update", "trends_us", 1)
    ]
    assert trends[0]["approx_traffic"] == 20000 and trends[0]["momentum"] >= 60


def test_second_run_adds_nothing(build, database):
    service, *_ = build()
    asyncio.run(service.run())
    count = len(rows(database))
    report = asyncio.run(service.run(force=True))
    assert report.new == 0 and report.blocked == 0 and len(rows(database)) == count


def test_nothing_is_due_straight_after_a_run(build, clock):
    service, fetcher, *_ = build()
    asyncio.run(service.run())
    fetcher.calls.clear()
    assert asyncio.run(service.run()).due == 0
    clock.advance(minutes=60)
    report = asyncio.run(service.run())
    assert report.due == 28  # the five 12-hour searches wait
    assert ('"v1"') in {etag for _, etag in fetcher.calls}


def test_near_duplicate_raises_momentum(build, database):
    first = NEWS.content
    second = first.replace(b"for Excel users - TechCrunch", b"for Excel users today - The Verge")
    second = second.replace(
        b'url="https://www.techcrunch.com">TechCrunch', b'url="https://theverge.com">The Verge'
    )

    def answer(url):
        if "news.google" not in url:
            return EMPTY
        later = "%22launches%22%20OR" in url
        return FetchResult(FetchStatus.OK, "200", second if later else first)

    service, *_ = build(answer)
    asyncio.run(service.run())
    original, copy = rows(database, "title LIKE '%Excel users%'")
    assert (original["status"], copy["status"]) == ("NEW", "SKIPPED_DUP")
    assert original["momentum"] > copy["momentum"] and copy["novelty"] == 0


def test_older_similar_story_lowers_novelty_only(build, database, clock):
    service, *_ = build()
    asyncio.run(service.run())
    clock.advance(days=2)

    def reworded(url):
        content = NEWS.content.replace(b"for Excel users -", b"for Excel users now -")
        return FetchResult(FetchStatus.OK, "200", content)

    service, *_ = build(reworded)
    asyncio.run(service.run(force=True))
    newer = rows(database, "title LIKE '%users now'")[0]
    assert (newer["status"], newer["novelty"]) == ("NEW", 0)


def test_skipped_languages(build, database):
    service, *_ = build(skip_languages=frozenset({"en"}))
    report = asyncio.run(service.run())
    assert report.new == 0 and rows(database) == []


def test_failures_are_counted_and_backed_off(build, database, clock):
    def broken(url):
        if "trends.google" in url:
            return FetchResult(FetchStatus.OK, "200", b"<html>oops</html>")
        return FetchResult(FetchStatus.ERROR, "503", retry_after=7200)

    service, _, pusher, _ = build(broken)
    report = asyncio.run(service.run())
    assert (report.failed, report.succeeded, pusher.pushed) == (33, False, [])
    clock.advance(minutes=90)
    # Searches wait the two hours the server asked for; trends retry after five minutes.
    assert asyncio.run(service.run()).due == 2
    stats = database.conn.execute(
        "SELECT SUM(errors), MAX(last_http) FROM feed_stats WHERE query_id = 'trends_us'"
    ).fetchone()
    assert tuple(stats) == (2, "malformed")


def test_a_crashing_feed_does_not_stop_the_run(build):
    def sometimes(url):
        if "geo=US" in url:
            raise RuntimeError("boom")
        return fixtures(url)

    service, *_ = build(sometimes)
    report = asyncio.run(service.run())
    assert (report.failed, report.succeeded) == (1, True) and report.new > 0


@pytest.mark.parametrize(
    ("answer", "monitors"),
    [
        (lambda url: EMPTY, [COLLECTOR_URL]),
        (lambda url: FetchResult(FetchStatus.NOT_MODIFIED, "304"), [COLLECTOR_URL]),
    ],
)
def test_feed_monitor_needs_items(build, answer, monitors):
    service, _, pusher, _ = build(answer)
    asyncio.run(service.run())
    assert pusher.pushed == monitors


def test_expiry_job(build, database, clock):
    service, *_ = build()
    asyncio.run(service.run())
    job = ExpiryJob(SqliteNewsStore(database), timedelta(hours=12), clock)
    assert asyncio.run(job.run()) == 0
    clock.advance(hours=13)
    assert asyncio.run(job.run()) == len(rows(database, "status = 'EXPIRED'")) > 0
