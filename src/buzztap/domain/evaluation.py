"""Stories waiting for the AI, its verdicts, and digest entries."""

from dataclasses import dataclass

from buzztap.domain.news import NewsStatus

INDIA_ONLY_EDITIONS = ("india", "trends_in")


@dataclass(frozen=True)
class Candidate:
    """A stored story with the rule-side score parts."""

    id: int
    title: str
    publisher: str
    query_id: str
    edition: str
    india_angle: bool
    momentum: int
    novelty: int
    credibility: int
    monetisation: int


@dataclass(frozen=True)
class Evaluation:
    """What the AI step decided about one story."""

    news_id: int
    status: NewsStatus
    usefulness: int
    content_potential: int
    ai_score: int
    final_score: int
    platform: str
    category: str
    hook: str
    risk_flags: tuple[str, ...]
    language: str
    is_major_update: bool


@dataclass(frozen=True)
class DigestEntry:
    """A story as it can appear in a digest."""

    id: int
    title: str
    publisher: str
    url: str
    edition: str
    final_score: int
    rule_score: int
    usefulness: int
    credibility: int
    platform: str
    risk_flags: tuple[str, ...] = ()
    traffic_label: str = ""
    is_major_update: bool = False
    is_update: bool = False  # similar to a posted topic, shown because it is a major update

    @property
    def india_only(self) -> bool:
        """True for India-edition and India-only items (global ones with a tag do not count)."""
        return self.edition in INDIA_ONLY_EDITIONS
