"""Wire the collector from settings and the database."""

import asyncio
from datetime import timedelta

import httpx

from buzztap.clients.kuma import KumaClient
from buzztap.collector.fetcher import FeedFetcher
from buzztap.collector.processor import CollectSettings
from buzztap.collector.service import CollectorConfig, CollectorService, CollectorStores
from buzztap.config import Settings
from buzztap.sources.holder import SourcesHolder
from buzztap.storage.database import Database
from buzztap.storage.feed_state import SqliteFeedStateStore
from buzztap.storage.feed_stats import SqliteFeedStatsStore
from buzztap.storage.news import SqliteNewsStore


def build_collector(
    settings: Settings, database: Database, sources: SourcesHolder, http: httpx.AsyncClient
) -> CollectorService:
    """Assemble a collector with SQLite storage and real network clients."""
    stores = CollectorStores(
        news=SqliteNewsStore(database),
        state=SqliteFeedStateStore(database),
        stats=SqliteFeedStatsStore(database),
    )
    return CollectorService(
        sources,
        FeedFetcher(http),
        stores,
        KumaClient(http),
        collector_config(settings),
        sleep=asyncio.sleep,
    )


def collector_config(settings: Settings) -> CollectorConfig:
    """Pick the collector's values out of the settings."""
    return CollectorConfig(
        items=CollectSettings(
            min_traffic=settings.MIN_TRAFFIC,
            fuzzy_threshold=settings.FUZZY_THRESHOLD,
            dedupe_window=timedelta(hours=settings.DEDUPE_WINDOW_H),
            skip_languages=frozenset(settings.skip_langs),
        ),
        trends_geos=settings.trends_geos,
        spacing_sec=settings.FETCH_SPACING_SEC,
        collector_push_url=settings.KUMA_PUSH_COLLECTOR.get_secret_value(),
        feed_push_url=settings.KUMA_PUSH_FEED.get_secret_value(),
    )
