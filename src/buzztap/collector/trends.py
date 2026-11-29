"""Google Trends RSS.

Parsed with ElementTree because `feedparser` keeps only the last `ht:news_item` of each entry.
"""

import logging
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

from pydantic import ValidationError

from buzztap.collector.results import ParsedFeed
from buzztap.collector.xml import parse_feed_xml
from buzztap.common.text import strip_html
from buzztap.domain.feeds import FeedItem, NewsLink
from buzztap.scoring.publishers import domain_of

log = logging.getLogger(__name__)

_NS = {"ht": "https://trends.google.com/trending/rss"}
_TRAFFIC_RE = re.compile(r"^([\d,.]+)\s*([KM]?)\+?$", re.IGNORECASE)
_MULTIPLIERS = {"": 1, "K": 1_000, "M": 1_000_000}


def parse_trends(content: bytes) -> ParsedFeed:
    """Parse a Trends feed into one item per trending term, with its news articles."""
    root = parse_feed_xml(content)
    if root is None or root.tag != "rss":
        return ParsedFeed(malformed=True)
    items = (_to_item(element) for element in root.iterfind("channel/item"))
    return ParsedFeed(tuple(item for item in items if item is not None))


def parse_traffic(label: str) -> int | None:
    """Turn a label such as `2,000+` or `100K+` into a number."""
    match = _TRAFFIC_RE.match(label.strip())
    if not match:
        return None
    number, suffix = match.groups()
    try:
        return int(float(number.replace(",", "")) * _MULTIPLIERS[suffix.upper()])
    except ValueError:
        return None


def _to_item(element: ET.Element) -> FeedItem | None:
    news = tuple(
        link
        for child in element.iterfind("ht:news_item", _NS)
        if (link := _to_link(child)) is not None
    )
    label = element.findtext("ht:approx_traffic", "", _NS)
    top = news[0] if news else None
    try:
        return FeedItem(
            title=element.findtext("title", ""),
            url=top.url if top else element.findtext("link", ""),
            publisher=top.source if top else "",
            publisher_domain=domain_of(top.url) if top else "",
            published_at=_published(element.findtext("pubDate", "")),
            news_items=news,
            traffic_label=label,
            approx_traffic=parse_traffic(label),
        )
    except ValidationError as exc:
        log.debug("trend skipped", extra={"problems": exc.error_count()})
        return None


def _to_link(element: ET.Element) -> NewsLink | None:
    def text(name: str) -> str:
        return strip_html(element.findtext(f"ht:news_item_{name}", "", _NS))

    try:
        return NewsLink(
            title=text("title"),
            url=element.findtext("ht:news_item_url", "", _NS),
            source=text("source"),
            snippet=text("snippet"),
        )
    except ValidationError:
        return None


def _published(value: str) -> datetime | None:
    try:
        return parsedate_to_datetime(value) if value else None
    except ValueError:
        return None
