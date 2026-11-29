"""Turn downloaded feeds into validated items. Feed content is untrusted."""

import logging
from calendar import timegm
from datetime import UTC, datetime
from typing import Any

import feedparser
from pydantic import ValidationError

from buzztap.collector.results import ParsedFeed
from buzztap.collector.trends import parse_trends
from buzztap.collector.xml import parse_feed_xml
from buzztap.common.text import normalise, strip_html
from buzztap.domain.feeds import MAX_TEXT_CHARS, FeedItem, FeedKind
from buzztap.scoring.publishers import domain_of

log = logging.getLogger(__name__)


def parse_feed(content: bytes, kind: FeedKind) -> ParsedFeed:
    """Parse a feed of the given kind. Invalid entries are skipped, never raised."""
    if kind is FeedKind.TRENDS:
        return parse_trends(content)
    return _parse_rss(content, strip_publisher=kind is FeedKind.GOOGLE_NEWS)


def _parse_rss(content: bytes, *, strip_publisher: bool) -> ParsedFeed:
    # Only bytes are passed in, so feedparser never fetches anything itself.
    document = feedparser.parse(content)
    converted = (_to_item(entry, strip_publisher) for entry in document.entries)
    items = tuple(item for item in converted if item is not None)
    if items:
        return ParsedFeed(items)
    # feedparser is lenient, so check that an empty result is a real, well-formed feed.
    return ParsedFeed(malformed=parse_feed_xml(content) is None)


def _to_item(entry: Any, strip_publisher: bool) -> FeedItem | None:
    source = entry.get("source") or {}
    publisher = str(source.get("title", ""))
    link = str(entry.get("link", ""))
    title = strip_html(str(entry.get("title", "")))
    if strip_publisher and publisher:
        title = title.removesuffix(f" - {publisher}")
    try:
        return FeedItem(
            title=title,
            url=link,
            publisher=publisher,
            publisher_domain=domain_of(str(source.get("href", "")) or link),
            snippet=_snippet(str(entry.get("summary", "")), title, publisher),
            published_at=_published(entry),
        )
    except ValidationError as exc:
        log.debug("feed entry skipped", extra={"problems": exc.error_count()})
        return None


def _snippet(summary: str, title: str, publisher: str) -> str:
    """Drop a summary that only repeats the title and publisher (Google News does)."""
    text = strip_html(summary)[:MAX_TEXT_CHARS]
    repeated = normalise(f"{title} {publisher}")
    return "" if normalise(text) in repeated else text


def _published(entry: Any) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    return datetime.fromtimestamp(timegm(parsed), UTC) if parsed else None
