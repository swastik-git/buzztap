"""Filter, deduplicate, score and store the items of one feed."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from buzztap.collector.dedupe import dedupe_key
from buzztap.collector.ports import NewsStore
from buzztap.collector.record import CandidateFacts, build_record
from buzztap.domain.feeds import Edition, FeedItem, FeedKind, FeedSource
from buzztap.domain.news import NewsRecord, NewsStatus, RecentItem
from buzztap.scoring.engine import Outcome, RuleEngine, Verdict
from buzztap.scoring.language import detect_language
from buzztap.scoring.parts import momentum_score
from buzztap.scoring.similarity import TitleIndex
from buzztap.sources.models import SourcesConfig

MOMENTUM_WINDOW = timedelta(hours=24)


@dataclass(frozen=True)
class CollectSettings:
    """The `.env` values that affect processing."""

    min_traffic: int
    fuzzy_threshold: int
    dedupe_window: timedelta
    skip_languages: frozenset[str]


@dataclass
class Counts:
    """New rows written for one feed."""

    new: int = 0
    blocked: int = 0


class ItemProcessor:
    """Built once per run, so it sees one consistent sources file and recent history."""

    def __init__(
        self,
        config: SourcesConfig,
        engine: RuleEngine,
        store: NewsStore,
        settings: CollectSettings,
        now: datetime,
    ) -> None:
        """Load the titles of the novelty window for comparison."""
        self._config = config
        self._engine = engine
        self._store = store
        self._settings = settings
        self._now = now
        window = timedelta(days=config.scoring_rules.novelty_window_days)
        self._index = TitleIndex(store.recent(now - window), settings.fuzzy_threshold)

    def process(self, source: FeedSource, items: tuple[FeedItem, ...]) -> Counts:
        """Store the items that pass the rules.

        Returns:
            How many new items were kept and how many were stored as blocked.

        Side effects:
            Writes to the news store.
        """
        counts = Counts()
        for item in items:
            self._process_item(source, item, counts)
        return counts

    def _process_item(self, source: FeedSource, item: FeedItem, counts: Counts) -> None:
        language = detect_language(item.title)
        if not self._wanted(source, item, language):
            return
        snippet = " ".join([item.snippet, *(f"{n.title} {n.snippet}" for n in item.news_items)])
        verdict = self._engine.evaluate(
            item.title, snippet, from_india=source.edition in (Edition.INDIA, Edition.TRENDS_IN)
        )
        # A trend is kept only if it matches the niche and nothing blocks it.
        blocked_trend = source.kind is FeedKind.TRENDS and verdict.outcome is Outcome.BLOCK
        if verdict.outcome is Outcome.DROP or blocked_trend:
            return
        key = dedupe_key(source.kind, item)
        if self._store.exists(key):
            if source.edition is Edition.TRENDS_IN:
                self._store.mark_india(key)
            return
        facts = CandidateFacts(source, item, verdict, language, key, self._now)
        if verdict.outcome is Outcome.BLOCK:
            counts.blocked += self._add_blocked(facts)
        else:
            counts.new += self._add_candidate(facts, f"{item.title} {snippet}", verdict)

    def _wanted(self, source: FeedSource, item: FeedItem, language: str) -> bool:
        if language in self._settings.skip_languages:
            return False
        if source.kind is FeedKind.DIRECT:
            return self._is_recent(item)
        if source.kind is not FeedKind.TRENDS:
            return True
        return (item.approx_traffic or 0) >= self._settings.min_traffic

    def _is_recent(self, item: FeedItem) -> bool:
        """True for a dated post inside the age limit of direct feeds."""
        if item.published_at is None:
            return False
        limit = timedelta(hours=self._config.collection.direct_max_age_hours)
        return self._now - item.published_at <= limit

    def _add_blocked(self, facts: CandidateFacts) -> int:
        record = build_record(facts, self._config, NewsStatus.SKIPPED_RISK)
        return int(self._store.add(record) is not None)

    def _add_candidate(self, facts: CandidateFacts, text: str, verdict: Verdict) -> int:
        """Store an accepted item; a near-duplicate of a recent one is marked as such."""
        similar = self._index.similar(facts.item.title)
        recent = [s for s in similar if self._now - s.first_seen_at <= self._settings.dedupe_window]
        status = NewsStatus.SKIPPED_DUP if recent else NewsStatus.NEW
        record = build_record(
            facts, self._config, status, text=text, match=verdict.match, seen_before=bool(similar)
        )
        news_id = self._store.add(record)
        if news_id is None:
            return 0
        self._index.add(_as_recent(news_id, record))
        self._update_momentum([*similar, _as_recent(news_id, record)])
        return int(status is NewsStatus.NEW)

    def _update_momentum(self, cluster: list[RecentItem]) -> None:
        """Recount coverage of a story and write it to the item that represents it."""
        covered = [s for s in cluster if self._now - s.first_seen_at <= MOMENTUM_WINDOW]
        if not covered:
            return
        primary = next((s for s in covered if s.status is NewsStatus.NEW), covered[-1])
        score = momentum_score(
            sources=len({s.source_domain for s in covered}),
            queries=len({s.query_id for s in covered}),
            approx_traffic=max((s.approx_traffic or 0 for s in covered), default=0),
            rules=self._config.scoring_rules.momentum,
        )
        self._store.set_momentum(primary.id, score)


def _as_recent(news_id: int, record: NewsRecord) -> RecentItem:
    fields = asdict(record)
    names = ("title", "status", "first_seen_at", "source_domain", "query_id", "approx_traffic")
    return RecentItem(id=news_id, **{name: fields[name] for name in names})
