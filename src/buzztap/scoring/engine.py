"""The rule filter chain of build plan Section 7, in order."""

from dataclasses import dataclass
from enum import StrEnum

from buzztap.scoring.matching import PhraseMatcher
from buzztap.scoring.niche import NicheMatch, NicheMatcher
from buzztap.sources.loader import LoadedSources
from buzztap.sources.rules import DropRule

UNVERIFIED_FLAG = "unverified"
NO_MATCH = NicheMatch((), 0)


class Outcome(StrEnum):
    """What happens to a story."""

    ACCEPT = "accept"
    BLOCK = "block"  # stored as SKIPPED_RISK
    DROP = "drop"  # not stored


@dataclass(frozen=True)
class Verdict:
    """The result of the filter chain."""

    outcome: Outcome
    reason: str = ""
    flags: tuple[str, ...] = ()
    match: NicheMatch = NO_MATCH
    india_angle: bool = False


class _CompiledDropRule:
    def __init__(self, rule: DropRule) -> None:
        self._drop = PhraseMatcher(rule.drop_if_any)
        self._unless = PhraseMatcher(rule.unless_any)

    def applies(self, title: str) -> bool:
        return self._drop.matches(title) and not self._unless.matches(title)


class RuleEngine:
    """Filters built once from a loaded sources file."""

    def __init__(self, sources: LoadedSources) -> None:
        """Compile every phrase list."""
        config = sources.config
        blocked = [p for group in config.block_keywords.values() for p in group]
        # Google's `-` operator is imperfect, so the exclusions are checked again here.
        self._blocked = PhraseMatcher([*blocked, *config.exclusion_terms])
        self._drop_rules = (
            ("funding_only", _CompiledDropRule(sources.funding_only)),
            ("academic_only", _CompiledDropRule(sources.academic_only)),
        )
        self._flags = PhraseMatcher(config.flag_keywords)
        self._niche = NicheMatcher(config)
        self._india = PhraseMatcher(config.india_angle.keywords)

    def evaluate(self, title: str, snippet: str = "", *, from_india: bool = False) -> Verdict:
        """Run the filters on one story.

        Args:
            title: Headline; the drop rules look only at this.
            snippet: Extra text used by the other filters.
            from_india: True for the India edition or Indian trends.

        Returns:
            Block, drop (with the reason) or accept with flags, matches and the India tag.
        """
        text = f"{title}\n{snippet}"
        blocked = self._blocked.find(text)
        if blocked:
            return Verdict(Outcome.BLOCK, reason=f"blocked phrase: {blocked[0]}")
        for name, rule in self._drop_rules:
            if rule.applies(title):
                return Verdict(Outcome.DROP, reason=name)
        match = self._niche.match(text)
        if not match.qualified:
            return Verdict(Outcome.DROP, reason="no niche keyword")
        flags = (UNVERIFIED_FLAG,) if self._flags.matches(text) else ()
        india = from_india or self._india.matches(text)
        return Verdict(Outcome.ACCEPT, flags=flags, match=match, india_angle=india)
