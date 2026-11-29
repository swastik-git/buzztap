"""Checks that span more than one field: errors stop the load, warnings are quality hints."""

from collections import Counter
from collections.abc import Iterable

from buzztap.sources.models import SourcesConfig
from buzztap.sources.query_url import check_query_url

WEIGHT_TOTAL = 100
_SHARE_TOLERANCE = 1e-9
USUAL_REFRESH_MINUTES = {"news": 60, "evergreen": 720}


def find_errors(cfg: SourcesConfig) -> list[str]:
    """Return one readable line per cross-reference problem."""
    return [
        *_query_errors(cfg),
        *_keyword_errors(cfg),
        *_total_errors(cfg),
    ]


def find_warnings(cfg: SourcesConfig) -> list[str]:
    """Return hints about settings that load but may not do what was meant."""
    return [*_keyword_warnings(cfg), *_feed_warnings(cfg)]


def _duplicates(values: Iterable[str]) -> list[tuple[str, int]]:
    return [(value, count) for value, count in Counter(values).items() if count > 1]


def _unknown_category(location: str, category: str, cfg: SourcesConfig) -> str:
    return f"{location}: unknown category {category!r} (valid: {', '.join(cfg.categories)})"


def _query_errors(cfg: SourcesConfig) -> list[str]:
    errors = [
        f"rss_queries: id {qid!r} is used {count} times"
        for qid, count in _duplicates(q.id for q in cfg.rss_queries)
    ]
    for i, query in enumerate(cfg.rss_queries):
        if query.category not in cfg.categories:
            errors.append(_unknown_category(f"rss_queries[{i}].category", query.category, cfg))
        url_error = check_query_url(query, cfg.global_query_exclusions)
        if url_error:
            errors.append(f"rss_queries[{i}].url ({query.id}): {url_error}")
    return errors


def _keyword_errors(cfg: SourcesConfig) -> list[str]:
    errors = [
        _unknown_category(f"keywords[{i}].category", k.category, cfg)
        for i, k in enumerate(cfg.keywords)
        if k.category not in cfg.categories
    ]
    errors += [
        f"keywords: {word!r} is listed {count} times"
        for word, count in _duplicates(k.keyword for k in cfg.keywords)
    ]
    return errors


def _total_errors(cfg: SourcesConfig) -> list[str]:
    errors = []
    total = sum(cfg.score_weights.model_dump().values())
    if total != WEIGHT_TOTAL:
        errors.append(f"score_weights: must add up to {WEIGHT_TOTAL}, got {total}")
    share = cfg.mix.global_share + cfg.mix.india_share
    if abs(share - 1) > _SHARE_TOLERANCE:
        errors.append(f"mix: global_share + india_share must equal 1, got {share}")
    return errors


def _keyword_warnings(cfg: SourcesConfig) -> list[str]:
    warnings = []
    matchable = cfg.matchable_keywords
    inert = sorted({k.keyword for k in cfg.keywords} - {k.keyword for k in matchable})
    if inert:
        warnings.append(f"P2 keywords never qualify an item on their own: {', '.join(inert)}")
    covered = {k.category for k in matchable}
    for category in sorted({q.category for q in cfg.active_queries} - covered):
        warnings.append(f"category {category} has active queries but no P0/P1 keywords")
    both = sorted({k.keyword for k in cfg.keywords} & set(cfg.weak_keywords))
    if both:
        warnings.append(f"listed as both keyword and weak keyword: {', '.join(both)}")
    return warnings


def _feed_warnings(cfg: SourcesConfig) -> list[str]:
    warnings = [
        f"{q.id}: {q.type} query refreshes every {q.refresh_minutes} min "
        f"(usual: {USUAL_REFRESH_MINUTES[q.type]})"
        for q in cfg.rss_queries
        if q.refresh_minutes != USUAL_REFRESH_MINUTES[q.type]
    ]
    warnings += [
        f"direct feed {feed.name!r} is enabled; check that its URL returns a feed"
        for feed in cfg.direct_feeds.feeds
        if feed.enabled
    ]
    return warnings
