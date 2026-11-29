"""Publisher domain, trust tier and credibility."""

from dataclasses import dataclass
from urllib.parse import urlsplit

from buzztap.sources.models import SourcesConfig

UNKNOWN_TIER = "unknown"
PRESS_WIRE_TIER = "press_wire"


@dataclass(frozen=True)
class SourceRating:
    """A publisher's tier and credibility score."""

    tier: str
    credibility: int


def domain_of(url: str) -> str:
    """Return the host without `www.`, or an empty string."""
    host = urlsplit(url).hostname or ""
    return host.removeprefix("www.")


def is_same_or_subdomain(domain: str, parent: str) -> bool:
    """True for `parent` itself and its subdomains, not look-alike names."""
    return domain == parent or domain.endswith(f".{parent}")


def rate_source(domain: str, url: str, config: SourcesConfig) -> SourceRating:
    """Rate a publisher.

    Args:
        domain: Publisher domain.
        url: Article or publisher URL, for low-value rules that include a path.
        config: Source tiers and low-value domains.

    Returns:
        The tier and its score, less the penalty for a low-value domain.
    """
    tiers = config.source_tiers
    ordered = (
        (PRESS_WIRE_TIER, tiers.press_wires),
        ("tier1", tiers.tier1),
        ("official", tiers.official),
        ("tier2", tiers.tier2),
    )
    tier = next(
        (name for name, hosts in ordered if any(is_same_or_subdomain(domain, h) for h in hosts)),
        UNKNOWN_TIER,
    )
    score: int = getattr(tiers.scores, tier)
    if any(_is_low_value(rule, domain, url) for rule in config.low_value_domains):
        score = max(score - config.low_value_penalty, 0)
    return SourceRating(tier, score)


def _is_low_value(rule: str, domain: str, url: str) -> bool:
    if "/" in rule:
        return rule in url
    if "." in rule:
        return is_same_or_subdomain(domain, rule)
    return rule in domain.split(".")
