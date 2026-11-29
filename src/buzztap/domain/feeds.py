"""Feeds to fetch and the items found in them."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

MAX_TITLE_CHARS = 500
MAX_TEXT_CHARS = 2000
MAX_URL_CHARS = 2048

# Feed content is untrusted: every text field is trimmed and bounded.
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE_CHARS)
]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_TEXT_CHARS)]
Url = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=MAX_URL_CHARS, pattern=r"^https?://")
]


class FeedKind(StrEnum):
    """How a feed is parsed."""

    GOOGLE_NEWS = "google_news"
    TRENDS = "trends"
    DIRECT = "direct"


class Edition(StrEnum):
    """Where an item came from."""

    GLOBAL = "global"
    INDIA = "india"
    TRENDS_US = "trends_us"
    TRENDS_IN = "trends_in"
    DIRECT = "direct"


@dataclass(frozen=True)
class FeedSource:
    """One feed to fetch."""

    id: str
    kind: FeedKind
    url: str
    edition: Edition
    refresh: timedelta
    query: str = ""
    geo: str | None = None


class NewsLink(BaseModel):
    """An article attached to a trend."""

    model_config = ConfigDict(frozen=True)

    title: Title
    url: Url
    source: Text = ""
    snippet: Text = ""


class FeedItem(BaseModel):
    """One validated entry of a feed."""

    model_config = ConfigDict(frozen=True)

    title: Title
    url: Url
    publisher: Text = ""
    publisher_domain: Text = ""
    snippet: Text = ""
    published_at: datetime | None = None
    news_items: tuple[NewsLink, ...] = ()
    traffic_label: Text = ""
    approx_traffic: int | None = None
