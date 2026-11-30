from datetime import timedelta

from buzztap.domain.news import NewsStatus
from buzztap.storage.control import SqliteControlStore
from buzztap.storage.digests import SqliteDigestStore
from buzztap.storage.evaluations import SqliteEvaluationStore
from tests.news_factory import add_story, status_of


def test_pending_orders_by_rule_score(database, clock):
    low = add_story(database, clock, "Low", rule_score=10)
    high = add_story(database, clock, "High", rule_score=90)
    add_story(database, clock, "Dup", status=NewsStatus.SKIPPED_DUP)
    store = SqliteEvaluationStore(database, clock)
    assert [c.id for c in store.pending(10)] == [high, low]
    assert [c.id for c in store.pending(1)] == [high]


def test_digest_lifecycle(database, clock):
    news_id = add_story(database, clock, "One", status=NewsStatus.SCORED)
    store = SqliteDigestStore(database)
    entry = store.candidates()[0]
    assert (entry.id, entry.url) == (news_id, "https://example.com/a?x=1&y=2")
    digest_id = store.create([news_id])
    assert status_of(database, news_id) == "SCORED"
    store.mark_sent(digest_id, clock())
    assert status_of(database, news_id) == "SHORTLISTED"
    assert store.candidates() == []
    assert store.reject_digest(digest_id, clock()) == 1
    assert store.rejected_titles(clock() - timedelta(hours=1)) == ["One"]
    assert store.rejected_titles(clock() + timedelta(hours=1)) == []


def test_votes_and_stats(database, clock):
    news_id = add_story(database, clock, "One")
    store = SqliteDigestStore(database)
    assert store.vote(news_id, 1, clock())
    assert not store.vote(999, 1, clock())
    stats = SqliteControlStore(database).stats(clock() - timedelta(days=7))
    assert (stats.collected, stats.liked, stats.liked_pct) == (1, 1, 100)


def test_controls_default_to_active_with_quiet_hours(database, clock):
    store = SqliteControlStore(database)
    assert not store.controls().paused and store.controls().respect_quiet_hours
    assert store.last_digest_at() == ""
    store.set_last_digest_at(clock())
    assert store.last_digest_at() == "2026-12-01T12:00:00Z"
