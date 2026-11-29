"""Build the database record of one item."""

from dataclasses import dataclass, replace
from datetime import datetime

from buzztap.domain.feeds import FeedItem, FeedSource
from buzztap.domain.news import NewsRecord, NewsStatus
from buzztap.scoring.engine import Verdict
from buzztap.scoring.niche import NicheMatch
from buzztap.scoring.parts import monetisation_score, novelty_score
from buzztap.scoring.publishers import rate_source
from buzztap.sources.models import SourcesConfig


@dataclass(frozen=True)
class CandidateFacts:
    """What is known about an item once it has passed the filters or been blocked."""

    source: FeedSource
    item: FeedItem
    verdict: Verdict
    language: str
    key: str
    seen_at: datetime


def build_record(
    facts: CandidateFacts,
    config: SourcesConfig,
    status: NewsStatus,
    *,
    text: str = "",
    match: NicheMatch | None = None,
    seen_before: bool = False,
) -> NewsRecord:
    """Combine an item with its rating and rule scores.

    Blocked items get no scores (`match` is None).
    """
    record = _unscored_record(facts, config, status)
    if match is None:
        return record
    return replace(
        record,
        matched_keywords=tuple(k.keyword for k in match.keywords),
        rule_score=match.score,
        novelty=novelty_score(seen_before),
        monetisation=monetisation_score(match, text, config.scoring_rules.monetisation),
    )


def _unscored_record(
    facts: CandidateFacts, config: SourcesConfig, status: NewsStatus
) -> NewsRecord:
    source, item, verdict = facts.source, facts.item, facts.verdict
    rating = rate_source(item.publisher_domain, item.url, config)
    return NewsRecord(
        dedupe_key=facts.key,
        title=item.title,
        status=status,
        first_seen_at=facts.seen_at,
        query=source.query or item.title,
        query_id=source.id,
        edition=source.edition.value,
        geo=source.geo,
        source_feed=source.url,
        source_domain=item.publisher_domain,
        source_tier=rating.tier,
        india_angle=verdict.india_angle,
        language=facts.language,
        flags=verdict.flags,
        news_items=tuple(_links(item)),
        traffic_label=item.traffic_label,
        approx_traffic=item.approx_traffic,
        published_at=item.published_at,
        credibility=rating.credibility,
    )


def _links(item: FeedItem) -> list[dict[str, str]]:
    """Trend articles, or the item itself, in the `news_items` shape of the spec."""
    if item.news_items:
        return [link.model_dump() for link in item.news_items]
    return [
        {"title": item.title, "url": item.url, "source": item.publisher, "snippet": item.snippet}
    ]
