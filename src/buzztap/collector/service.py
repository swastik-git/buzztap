"""One collector run: fetch every due feed, process it, record statistics and report health."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from buzztap.collector.parsers import parse_feed
from buzztap.collector.plan import build_plan, is_due
from buzztap.collector.ports import FeedStateStore, FeedStatsStore, Fetcher, NewsStore
from buzztap.collector.processor import CollectSettings, ItemProcessor
from buzztap.collector.results import FetchResult, FetchStatus, RunReport
from buzztap.common.clock import Clock, utc_now
from buzztap.common.logging import log_context
from buzztap.domain.feeds import FeedSource
from buzztap.domain.news import FeedState, FeedStats
from buzztap.ops.ports import HeartbeatPusher
from buzztap.scoring.engine import RuleEngine
from buzztap.sources.holder import SourcesHolder

log = logging.getLogger(__name__)

BACKOFF_BASE = timedelta(minutes=5)
BACKOFF_MAX = timedelta(hours=6)
Sleeper = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class CollectorStores:
    """Where the collector reads and writes."""

    news: NewsStore
    state: FeedStateStore
    stats: FeedStatsStore


@dataclass(frozen=True)
class CollectorConfig:
    """The collector's `.env` values."""

    items: CollectSettings
    trends_geos: list[str]
    spacing_sec: float
    collector_push_url: str
    feed_push_url: str


class CollectorService:
    """Runs collections. Safe to repeat: stored items are never added twice."""

    def __init__(
        self,
        sources: SourcesHolder,
        fetcher: Fetcher,
        stores: CollectorStores,
        pusher: HeartbeatPusher,
        config: CollectorConfig,
        *,
        sleep: Sleeper,
        clock: Clock = utc_now,
    ) -> None:
        """Every collaborator is injected."""
        self._sources = sources
        self._fetcher = fetcher
        self._stores = stores
        self._pusher = pusher
        self._config = config
        self._sleep = sleep
        self._clock = clock

    async def run(self, *, force: bool = False) -> RunReport:
        """Fetch what is due.

        Args:
            force: Ignore refresh intervals and backoff.

        Returns:
            Counts per feed.

        Side effects:
            Stores news, updates feed state and statistics, and pushes the Kuma monitors.
        """
        loaded = self._sources.current
        now = self._clock()
        plan = build_plan(loaded.config, self._config.trends_geos)
        due = [s for s in plan if force or is_due(s, self._stores.state.get(s.id), now)]
        processor = ItemProcessor(
            loaded.config, RuleEngine(loaded), self._stores.news, self._config.items, now
        )
        feeds = []
        for position, source in enumerate(due):
            if position:
                await self._sleep(self._config.spacing_sec)
            with log_context(query_id=source.id):
                feeds.append(await self._collect(source, processor))
        report = RunReport(tuple(feeds))
        await self._report_health(report)
        return report

    async def _collect(self, source: FeedSource, processor: ItemProcessor) -> FeedStats:
        """Handle one feed. A failure is counted and never stops the run."""
        try:
            stats = await self._fetch_and_process(source, processor)
        except Exception:  # one bad feed must not stop the others
            log.error("feed failed", exc_info=True)
            stats = FeedStats(source.id, errors=1, last_http="crashed")
        self._stores.stats.add(self._clock().strftime("%Y-%m-%d"), stats)
        return stats

    async def _fetch_and_process(self, source: FeedSource, processor: ItemProcessor) -> FeedStats:
        state = self._stores.state.get(source.id)
        result = await self._fetcher.fetch(source.url, state.etag, state.last_modified)
        now = self._clock()
        if result.status is FetchStatus.ERROR:
            self._stores.state.save(_after_failure(state, result, now))
            log.warning("feed fetch failed", extra={"http": result.http})
            return FeedStats(source.id, errors=1, last_http=result.http)
        if result.status is FetchStatus.NOT_MODIFIED:
            self._stores.state.save(
                replace(state, last_fetched_at=now, failures=0, backoff_until=None)
            )
            return FeedStats(source.id, last_http=result.http)
        parsed = parse_feed(result.content, source.kind)
        if parsed.malformed:
            self._stores.state.save(_after_failure(state, result, now))
            log.warning("feed is malformed")
            return FeedStats(source.id, errors=1, last_http="malformed")
        counts = processor.process(source, parsed.items)
        # Cache headers are saved only after the items are stored, so a crash refetches them.
        self._stores.state.save(
            FeedState(source.id, result.etag, result.last_modified, last_fetched_at=now)
        )
        log.info("feed collected", extra={"fetched": len(parsed.items), "new": counts.new})
        return FeedStats(
            source.id,
            fetched=len(parsed.items),
            new_after_dedupe=counts.new,
            blocked=counts.blocked,
            last_http=result.http,
        )

    async def _report_health(self, report: RunReport) -> None:
        log.info(
            "collection finished",
            extra={"feeds": report.due, "failed": report.failed, "new": report.new},
        )
        if report.succeeded:
            await self._pusher.push(self._config.collector_push_url)
        if report.fetched:
            await self._pusher.push(self._config.feed_push_url)


def _after_failure(state: FeedState, result: FetchResult, now: datetime) -> FeedState:
    """Back off longer after each failure, or as long as the server asked."""
    failures = state.failures + 1
    delay = min(BACKOFF_BASE * (2 ** (failures - 1)), BACKOFF_MAX)
    if result.retry_after:
        delay = max(delay, min(timedelta(seconds=result.retry_after), BACKOFF_MAX))
    return replace(state, failures=failures, backoff_until=now + delay)
