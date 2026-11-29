from datetime import UTC, datetime

import pytest

from buzztap.collector.dedupe import dedupe_key
from buzztap.collector.parsers import parse_feed
from buzztap.collector.trends import parse_traffic
from buzztap.domain.feeds import FeedKind
from tests.factories import FIXTURES

NEWS = (FIXTURES / "google_news.xml").read_bytes()
TRENDS = (FIXTURES / "trends.xml").read_bytes()
EMPTY = b'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title></channel></rss>'


def test_google_news_items():
    parsed = parse_feed(NEWS, FeedKind.GOOGLE_NEWS)
    assert not parsed.malformed
    # The entry without a title and the javascript: link are rejected.
    assert len(parsed.items) == 4
    first = parsed.items[0]
    assert first.title == "ChatGPT rolls out a new feature for Excel users"
    assert (first.publisher, first.publisher_domain) == ("TechCrunch", "techcrunch.com")
    assert first.snippet == ""
    assert first.published_at == datetime(2026, 11, 30, 9, 0, tzinfo=UTC)


def test_direct_feed_keeps_title_and_summary():
    feed = (
        b'<rss version="2.0"><channel><item><title>New - Thing</title>'
        b"<link>https://blog.example/p</link><description>About the thing</description>"
        b"</item></channel></rss>"
    )
    item = parse_feed(feed, FeedKind.DIRECT).items[0]
    assert (item.title, item.snippet, item.publisher_domain) == (
        "New - Thing",
        "About the thing",
        "blog.example",
    )


def test_trends_keep_every_news_item():
    parsed = parse_feed(TRENDS, FeedKind.TRENDS)
    first = parsed.items[0]
    assert (first.title, first.approx_traffic, first.traffic_label) == (
        "gemini update",
        20000,
        "20K+",
    )
    assert [n.source for n in first.news_items] == ["The Indian Express", "Mint"]
    assert first.publisher_domain == "indianexpress.com"
    assert first.news_items[1].title == "Gemini & you: a guide"
    assert len(parsed.items) == 3


@pytest.mark.parametrize("kind", list(FeedKind))
def test_empty_feed_is_not_malformed(kind):
    parsed = parse_feed(EMPTY, kind)
    assert parsed.items == () and not parsed.malformed


@pytest.mark.parametrize("kind", list(FeedKind))
@pytest.mark.parametrize(
    "content", [b"", b"<html><body>Error 503</body></html>", b"<rss><channel><item>"]
)
def test_malformed_feed(kind, content):
    parsed = parse_feed(content, kind)
    assert parsed.items == () and parsed.malformed


def test_entity_declarations_are_refused():
    bomb = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss><channel/></rss>'
    assert parse_feed(bomb, FeedKind.TRENDS).malformed


@pytest.mark.parametrize(
    ("label", "number"),
    [
        ("100+", 100),
        ("2,000+", 2000),
        ("50K+", 50000),
        ("1.5M+", 1500000),
        ("lots", None),
        (".+", None),
    ],
)
def test_traffic_labels(label, number):
    assert parse_traffic(label) == number


def test_dedupe_keys():
    news = parse_feed(NEWS, FeedKind.GOOGLE_NEWS).items
    trend = parse_feed(TRENDS, FeedKind.TRENDS).items[0]
    assert dedupe_key(FeedKind.GOOGLE_NEWS, news[0]) == (
        "chatgpt rolls out a new feature for excel users|techcrunch.com"
    )
    assert dedupe_key(FeedKind.TRENDS, trend) == "trend|gemini update"
    other = news[0].model_copy(update={"title": "A different story"})
    assert dedupe_key(FeedKind.GOOGLE_NEWS, other) != dedupe_key(FeedKind.GOOGLE_NEWS, news[0])
