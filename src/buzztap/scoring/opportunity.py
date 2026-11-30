"""The final 0-100 opportunity score (build plan Section 7), weighted by `sources.yaml`."""

from dataclasses import dataclass

from buzztap.sources.models import ScoreWeights

_FULL = 100


@dataclass(frozen=True)
class ScoreParts:
    """Every factor, 0-100. `usefulness` and `content_potential` come from the AI."""

    usefulness: int
    content_potential: int
    momentum: int
    novelty: int
    credibility: int
    monetisation: int
    india_angle: bool


def opportunity_score(parts: ScoreParts, weights: ScoreWeights) -> int:
    """Return the weighted sum of the seven factors."""
    total = (
        weights.practical_usefulness * parts.usefulness
        + weights.content_potential * parts.content_potential
        + weights.trending_momentum * parts.momentum
        + weights.novelty * parts.novelty
        + weights.source_credibility * parts.credibility
        + weights.monetisation_relevance * parts.monetisation
        + weights.india_relevance * (_FULL if parts.india_angle else 0)
    )
    return round(total / _FULL)


def ai_score(usefulness: int, content_potential: int, weights: ScoreWeights) -> int:
    """The AI factors alone, scaled to 0-100."""
    total_weight = weights.practical_usefulness + weights.content_potential
    if not total_weight:
        return 0
    weighted = (
        weights.practical_usefulness * usefulness + weights.content_potential * content_potential
    )
    return round(weighted / total_weight)


def passes_gates(usefulness: int, credibility: int, *, min_useful: int, min_credible: int) -> bool:
    """A story below either gate is dropped, however much momentum it has."""
    return usefulness >= min_useful and credibility >= min_credible
