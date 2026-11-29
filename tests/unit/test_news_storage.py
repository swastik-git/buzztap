import json
from datetime import timedelta

import pytest

from buzztap.domain.news import FeedState, FeedStats, NewsRecord, NewsStatus
from buzztap.storage.feed_state import SqliteFeedStateStore
from buzztap.storage.feed_stats import SqliteFeedStatsStore
from buzztap.storage.news import SqliteNewsStore


def record(clock, key="k", status=NewsStatus.NEW, **overrides) -> NewsRecord:
    values = {
        "dedupe_key": key,
        "title": "A title",
        "status": status,
        "first_seen_at": clock(),
        "query": "q",
        "query_id": "q01",
        "edition": "global",
        "geo": "US",
        "source_feed": "https://example.com",
        "source_domain": "a.com",
        "source_tier": "unknown",
        "india_angle": False,
        "language": "en",
        "matched_keywords": ("chatgpt",),
        **overrides,
    }
    return NewsRecord(**values)


def test_add_once_and_read_back(database, clock):
    store = SqliteNewsStore(database)
    assert not store.exists("k")
    news_id = store.add(record(clock, published_at=clock(), rule_score=70))
    assert news_id is not None and store.exists("k")
    assert store.add(record(clock)) is None
    row = database.conn.execute("SELECT * FROM news").fetchone()
    assert json.loads(row["matched_keywords"]) == ["chatgpt"]
    assert row["pub_at"] == "2026-12-01T12:00:00Z" and row["rule_score"] == 70
    store.mark_india("k")
    store.set_momentum(news_id, 55)
    row = database.conn.execute("SELECT * FROM news").fetchone()
    assert (row["india_angle"], row["momentum"]) == (1, 55)


def test_recent_skips_blocked_and_old(database, clock):
    store = SqliteNewsStore(database)
    store.add(record(clock, "old", first_seen_at=clock() - timedelta(days=8)))
    store.add(record(clock, "new", approx_traffic=5000))
    store.add(record(clock, "blocked", NewsStatus.SKIPPED_RISK))
    found = store.recent(clock() - timedelta(days=7))
    assert [(i.query_id, i.approx_traffic, i.status) for i in found] == [
        ("q01", 5000, NewsStatus.NEW)
    ]
    assert found[0].first_seen_at == clock()


@pytest.mark.parametrize(
    ("status", "expires"),
    [
        (NewsStatus.NEW, True),
        (NewsStatus.SHORTLISTED, True),
        (NewsStatus.POSTED, False),
        (NewsStatus.REJECTED, False),
        (NewsStatus.SKIPPED_DUP, False),
        (NewsStatus.SKIPPED_RISK, False),
    ],
)
def test_expiry_by_status(database, clock, status, expires):
    store = SqliteNewsStore(database)
    store.add(record(clock, status=status))
    clock.advance(hours=12)
    assert store.expire(clock() - timedelta(hours=12), clock()) == int(expires)


def test_young_items_do_not_expire(database, clock):
    store = SqliteNewsStore(database)
    store.add(record(clock))
    clock.advance(hours=11)
    assert store.expire(clock() - timedelta(hours=12), clock()) == 0


def test_feed_state_round_trip(database, clock):
    store = SqliteFeedStateStore(database)
    assert store.get("q01") == FeedState("q01")
    state = FeedState("q01", "e", "m", clock(), 2, clock() + timedelta(minutes=10))
    store.save(state)
    assert store.get("q01") == state
    store.save(FeedState("q01"))
    assert store.get("q01") == FeedState("q01")


def test_feed_stats_add_up(database):
    store = SqliteFeedStatsStore(database)
    store.add("2026-11-30", FeedStats("q01", fetched=5, new_after_dedupe=2, last_http="200"))
    store.add("2026-12-01", FeedStats("q01", fetched=3, errors=1, last_http="503"))
    store.add("2026-12-01", FeedStats("q01", blocked=1, last_http="429"))
    store.add("2026-12-01", FeedStats("q02", fetched=1, last_http="200"))
    first, second = store.report("2026-11-01")
    assert first == FeedStats("q01", 8, 2, 1, 0, 0, 1, "429")
    assert second.query_id == "q02"
    assert store.report("2027-01-01") == []
