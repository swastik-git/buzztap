"""Rule-side parts of the opportunity score (0-100 each)."""

from buzztap.scoring.matching import PhraseMatcher
from buzztap.scoring.niche import MAX_SCORE, NicheMatch
from buzztap.sources.scoring_models import MomentumRules, MonetisationRules


def momentum_score(
    sources: int, queries: int, approx_traffic: int | None, rules: MomentumRules
) -> int:
    """Score coverage and search interest.

    Args:
        sources: Distinct publishers covering the story in the last 24 hours.
        queries: Distinct feeds it came from.
        approx_traffic: Google Trends search figure, if any.
        rules: Points from `sources.yaml`.

    Returns:
        0-100.
    """
    traffic = approx_traffic or 0
    traffic_points = max((s.points for s in rules.traffic if traffic >= s.min), default=0)
    points = (
        max(sources, 0) * rules.per_source
        + max(queries - 1, 0) * rules.per_extra_query
        + traffic_points
    )
    return min(points, MAX_SCORE)


def novelty_score(seen_before: bool) -> int:
    """Full marks unless a similar story was collected within the novelty window."""
    return 0 if seen_before else MAX_SCORE


def monetisation_score(match: NicheMatch, text: str, rules: MonetisationRules) -> int:
    """Score stories about products that can earn money.

    A P0 product keyword scores highest; any product keyword or a free or affiliate term
    scores less.
    """
    products = [k for k in match.keywords if k.intent == "product"]
    if any(k.priority == "P0" for k in products):
        return rules.p0_product
    if products or PhraseMatcher(rules.free_terms).matches(text):
        return rules.product_or_free
    return 0
