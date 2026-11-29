"""Which feeds exist and which are due."""

from datetime import datetime, timedelta

from buzztap.domain.feeds import Edition, FeedKind, FeedSource
from buzztap.domain.news import FeedState
from buzztap.sources.models import SourcesConfig

# The job runs on the hour tick; without slack a 60-minute feed would be due every second tick.
DUE_TOLERANCE = timedelta(minutes=5)
_TREND_EDITIONS = {"US": Edition.TRENDS_US, "IN": Edition.TRENDS_IN}


def build_plan(config: SourcesConfig, trends_geos: list[str]) -> list[FeedSource]:
    """List active searches, Trends regions and enabled direct feeds, in that order.

    Args:
        config: Loaded sources.
        trends_geos: Google Trends regions from settings.

    Returns:
        US comes before IN, so a term trending in both is stored once and tagged for India.
    """
    return [
        *_search_feeds(config),
        *_trend_feeds(config, trends_geos),
        *_direct_feeds(config),
    ]


def is_due(source: FeedSource, state: FeedState, now: datetime) -> bool:
    """True if the refresh interval has passed and the feed is not backing off."""
    if state.backoff_until and now < state.backoff_until:
        return False
    if state.last_fetched_at is None:
        return True
    return now - state.last_fetched_at >= source.refresh - DUE_TOLERANCE


def _search_feeds(config: SourcesConfig) -> list[FeedSource]:
    return [
        FeedSource(
            id=q.id,
            kind=FeedKind.GOOGLE_NEWS,
            url=q.url,
            edition=Edition(q.edition),
            refresh=timedelta(minutes=q.refresh_minutes),
            query=q.query,
            geo="IN" if q.edition == "india" else "US",
        )
        for q in config.active_queries
    ]


def _trend_feeds(config: SourcesConfig, geos: list[str]) -> list[FeedSource]:
    collection = config.collection
    return [
        FeedSource(
            id=_TREND_EDITIONS[geo].value,
            kind=FeedKind.TRENDS,
            url=collection.trends_url.format(geo=geo),
            edition=_TREND_EDITIONS[geo],
            refresh=timedelta(minutes=collection.trends_refresh_minutes),
            geo=geo,
        )
        for geo in sorted(geos, key=lambda g: g != "US")
    ]


def _direct_feeds(config: SourcesConfig) -> list[FeedSource]:
    refresh = timedelta(minutes=config.collection.direct_refresh_minutes)
    return [
        FeedSource(
            id=f"feed:{feed.name}",
            kind=FeedKind.DIRECT,
            url=feed.url,
            edition=Edition.DIRECT,
            refresh=refresh,
            query=feed.name,
        )
        for feed in config.direct_feeds.feeds
        if feed.enabled
    ]
