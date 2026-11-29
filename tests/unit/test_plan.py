from datetime import timedelta

import pytest

from buzztap.collector.plan import build_plan, is_due
from buzztap.domain.feeds import Edition, FeedKind
from buzztap.domain.news import FeedState
from buzztap.sources.loader import load_sources
from tests.factories import SOURCES_PATH, FakeClock


@pytest.fixture(scope="module")
def config():
    return load_sources(SOURCES_PATH).config


def test_plan_lists_active_searches_and_trends(config):
    plan = build_plan(config, ["IN", "US"])
    searches = [s for s in plan if s.kind is FeedKind.GOOGLE_NEWS]
    assert len(searches) == 25 and len(plan) == 27
    assert [s.id for s in plan[-2:]] == ["trends_us", "trends_in"]
    assert plan[-1].url.endswith("?geo=IN") and plan[-1].edition is Edition.TRENDS_IN
    by_id = {s.id: s for s in plan}
    assert "q11" not in by_id  # inactive
    assert by_id["q07"].refresh == timedelta(minutes=720)
    assert (by_id["q27"].edition, by_id["q27"].geo) == (Edition.INDIA, "IN")


def test_only_enabled_direct_feeds(config):
    feeds = config.direct_feeds.feeds
    enabled = feeds[0].model_copy(update={"enabled": True})
    direct = config.direct_feeds.model_copy(update={"feeds": [enabled, *feeds[1:]]})
    plan = build_plan(config.model_copy(update={"direct_feeds": direct}), [])
    assert [s.id for s in plan if s.kind is FeedKind.DIRECT] == [f"feed:{enabled.name}"]


@pytest.mark.parametrize(
    ("minutes_ago", "due"), [(None, True), (30, False), (55, True), (61, True)]
)
def test_due_by_refresh_interval(config, minutes_ago, due):
    source = build_plan(config, [])[0]
    now = FakeClock()()
    last = None if minutes_ago is None else now - timedelta(minutes=minutes_ago)
    assert is_due(source, FeedState(source.id, last_fetched_at=last), now) is due


def test_backoff_delays_a_feed(config):
    source = build_plan(config, [])[0]
    now = FakeClock()()
    state = FeedState(source.id, backoff_until=now + timedelta(minutes=1))
    assert not is_due(source, state, now)
    assert is_due(source, state, now + timedelta(minutes=1))
