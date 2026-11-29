"""Does a story fit the niche, and how strongly?"""

from dataclasses import dataclass

from buzztap.scoring.matching import PhraseMatcher
from buzztap.sources.models import Keyword, SourcesConfig

MAX_SCORE = 100
_CONTEXT_INTENT = "how-to"
_PRODUCT_INTENT = "product"


@dataclass(frozen=True)
class NicheMatch:
    """The keywords that qualified a story and its niche score."""

    keywords: tuple[Keyword, ...]
    score: int

    @property
    def qualified(self) -> bool:
        """True if at least one P0 or P1 keyword counts."""
        return bool(self.keywords)


class NicheMatcher:
    """Applies the keyword rules.

    Only P0 and P1 keywords qualify; weak keywords alone never do. A `how-to` keyword such as
    "tips" counts only beside an AI term or a product keyword. Intent boosts add to the score
    only when something qualified.
    """

    def __init__(self, config: SourcesConfig) -> None:
        """Compile the keyword, context and boost phrases."""
        self._keywords = {k.keyword: k for k in config.matchable_keywords}
        self._matcher = PhraseMatcher(self._keywords)
        self._context = PhraseMatcher(config.scoring_rules.ai_context_terms)
        self._boosts = config.intent_boosts
        self._boost_matcher = PhraseMatcher(self._boosts)
        self._base = config.scoring_rules.niche_base

    def match(self, text: str) -> NicheMatch:
        """Score a story's title and snippet."""
        found = [self._keywords[phrase] for phrase in self._matcher.find(text)]
        counted = tuple(self._apply_context_rule(found, text))
        if not counted:
            return NicheMatch((), 0)
        best = self._base.P0 if any(k.priority == "P0" for k in counted) else self._base.P1
        boost = sum(self._boosts[phrase] for phrase in self._boost_matcher.find(text))
        return NicheMatch(counted, min(best + boost, MAX_SCORE))

    def _apply_context_rule(self, found: list[Keyword], text: str) -> list[Keyword]:
        has_context = self._context.matches(text) or any(k.intent == _PRODUCT_INTENT for k in found)
        return [k for k in found if has_context or k.intent != _CONTEXT_INTENT]
