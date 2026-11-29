"""Pydantic models that mirror the structure of `config/sources.yaml`."""

import shlex
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Priority = Literal["P0", "P1", "P2"]
Edition = Literal["global", "india"]
Intent = Literal["product", "news", "how-to", "problem", "india"]
NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Term = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1)]
CategoryId = Annotated[str, StringConstraints(pattern=r"^C\d+$")]
QueryId = Annotated[str, StringConstraints(pattern=r"^q\d+$")]
Percent = Annotated[int, Field(ge=0, le=100)]
Share = Annotated[float, Field(ge=0, le=1)]

# Only these priorities can qualify an item (build plan Section 7).
MATCHING_PRIORITIES = ("P0", "P1")


class StrictModel(BaseModel):
    """Base model: unknown keys are errors, so a typo cannot be silently ignored."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Category(StrictModel):
    """A content category."""

    name: NonEmpty
    priority: Priority
    why: str = ""


class RssQuery(StrictModel):
    """One Google News search."""

    id: QueryId
    category: CategoryId
    priority: Priority
    type: Literal["news", "evergreen"]
    active: bool
    refresh_minutes: int = Field(gt=0)
    edition: Edition
    query: NonEmpty
    url: NonEmpty


class Keyword(StrictModel):
    """A niche keyword."""

    category: CategoryId
    keyword: Term
    priority: Priority
    intent: Intent


class IndiaAngle(StrictModel):
    """Terms that tag an item `india_angle`."""

    note: str = Field("", alias="_note")
    keywords: list[Term] = Field(min_length=1)


class Mix(StrictModel):
    """Global versus India share of the digest."""

    global_share: Share
    india_share: Share
    digest_rule: NonEmpty


class ScoreWeights(StrictModel):
    """Weights of the opportunity score; they add up to 100."""

    practical_usefulness: Percent
    trending_momentum: Percent
    novelty: Percent
    content_potential: Percent
    source_credibility: Percent
    monetisation_relevance: Percent
    india_relevance: Percent


class DirectFeed(StrictModel):
    """A non-Google feed."""

    name: NonEmpty
    url: NonEmpty
    enabled: bool


class DirectFeeds(StrictModel):
    """All non-Google feeds."""

    note: str = Field("", alias="_note")
    feeds: list[DirectFeed] = []
    no_feed_check_manually: list[str] = []


class Rules(StrictModel):
    """Prose rules; `funding_only` and `academic_only` are also parsed."""

    discovery_quality_gate: NonEmpty
    funding_only: NonEmpty
    academic_only: NonEmpty
    press_release: NonEmpty
    weak_only: NonEmpty
    trends_filter: NonEmpty
    unverified: NonEmpty


class TierScores(StrictModel):
    """Credibility score per source tier."""

    tier1: Percent
    official: Percent
    tier2: Percent
    unknown: Percent
    press_wire: Percent


class SourceTiers(StrictModel):
    """Publisher domains by trust level."""

    tier1: list[Term] = Field(min_length=1)
    tier2: list[Term] = Field(min_length=1)
    official: list[Term] = Field(min_length=1)
    press_wires: list[Term] = Field(min_length=1)
    scores: TierScores


class SourcesConfig(StrictModel):
    """The whole file."""

    generated: str
    niche: NonEmpty
    categories: dict[str, Category] = Field(min_length=1)
    rss_queries: list[RssQuery] = Field(min_length=1)
    keywords: list[Keyword] = Field(min_length=1)
    weak_keywords: list[Term]
    block_keywords: dict[str, Annotated[list[Term], Field(min_length=1)]] = Field(min_length=1)
    flag_keywords: list[Term]
    india_angle: IndiaAngle
    mix: Mix
    score_weights: ScoreWeights
    global_query_exclusions: NonEmpty
    intent_boosts: dict[Term, Percent]
    direct_feeds: DirectFeeds
    low_value_domains: list[Term]
    low_value_penalty: Percent
    rules: Rules
    source_tiers: SourceTiers

    @model_validator(mode="before")
    @classmethod
    def _drop_boost_note(cls, data: Any) -> Any:
        """Remove the `_note` comment key that sits among the boost numbers."""
        if isinstance(data, dict) and isinstance(data.get("intent_boosts"), dict):
            boosts = {k: v for k, v in data["intent_boosts"].items() if k != "_note"}
            return {**data, "intent_boosts": boosts}
        return data

    @property
    def active_queries(self) -> list[RssQuery]:
        """Queries that are switched on."""
        return [q for q in self.rss_queries if q.active]

    @property
    def matchable_keywords(self) -> list[Keyword]:
        """Keywords that can qualify an item."""
        return [k for k in self.keywords if k.priority in MATCHING_PRIORITIES]

    @property
    def exclusion_terms(self) -> list[str]:
        """The `global_query_exclusions` terms, for re-checking in Python."""
        return [t.lstrip("-").lower() for t in shlex.split(self.global_query_exclusions)]
