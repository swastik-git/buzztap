"""Models for the collection, scoring, evaluation and drafting sections of `sources.yaml`."""

from pydantic import Field

from buzztap.sources.base import NonEmpty, Percent, StrictModel, Term


class Collection(StrictModel):
    """How feeds without their own refresh interval are fetched."""

    trends_url: str = Field(pattern=r"^https://.*\{geo\}")
    trends_refresh_minutes: int = Field(gt=0)
    direct_refresh_minutes: int = Field(gt=0)
    # Publisher feeds list years of posts; only recent ones are news.
    direct_max_age_hours: int = Field(gt=0)


class NicheBase(StrictModel):
    """Starting niche score for the best keyword priority matched."""

    P0: Percent
    P1: Percent


class TrafficStep(StrictModel):
    """Momentum points once a Trends traffic figure reaches `min`."""

    min: int = Field(ge=0)
    points: Percent


class MomentumRules(StrictModel):
    """How coverage and search traffic turn into momentum."""

    per_source: Percent
    per_extra_query: Percent
    traffic: list[TrafficStep]


class MonetisationRules(StrictModel):
    """Points for stories about tools that can earn money."""

    p0_product: Percent
    product_or_free: Percent
    free_terms: list[Term]


class ScoringRules(StrictModel):
    """Points behind the rule-based parts of the score."""

    niche_base: NicheBase
    ai_context_terms: list[Term] = Field(min_length=1)
    novelty_window_days: int = Field(gt=0)
    momentum: MomentumRules
    monetisation: MonetisationRules


class EvaluationRules(StrictModel):
    """Limits and risk flags of the AI evaluation."""

    batch_size: int = Field(ge=1, le=50)
    max_output_tokens: int = Field(ge=200, le=5000)
    risk_skip_flags: list[Term] = Field(min_length=1)
    risk_warn_flags: list[Term]


class DraftingRules(StrictModel):
    """Post writing limits."""

    max_output_tokens: int = Field(ge=500, le=4000)
    template_hashtags: list[NonEmpty] = Field(min_length=1, max_length=10)
