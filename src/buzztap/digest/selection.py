"""Which evaluated stories go into a digest. Pure logic."""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

from rapidfuzz import fuzz

from buzztap.common.text import normalise
from buzztap.domain.evaluation import DigestEntry
from buzztap.scoring.opportunity import passes_gates

_PICKS_PER_CAP = 10


@dataclass(frozen=True)
class SelectionRules:
    """Thresholds and the India cap."""

    min_final: int
    min_usefulness: int
    min_credibility: int
    max_items: int
    fuzzy_threshold: int
    india_only_per_10: int

    @property
    def india_cap(self) -> int:
        """India-only items allowed in a digest of `max_items` (rounded up)."""
        return math.ceil(self.max_items * self.india_only_per_10 / _PICKS_PER_CAP)


@dataclass(frozen=True)
class Selection:
    """The picks, and stories to mark as already seen."""

    picks: tuple[DigestEntry, ...] = ()
    duplicates: tuple[int, ...] = ()


def select(
    candidates: Sequence[DigestEntry],
    rules: SelectionRules,
    rejected: Sequence[str] = (),
    cooling: Sequence[str] = (),
) -> Selection:
    """Choose a digest.

    Args:
        candidates: Evaluated stories, best first.
        rules: Thresholds.
        rejected: Titles rejected or posted recently; similar stories are duplicates.
        cooling: Headlines in cooldown; similar stories are hidden unless a major update.

    Returns:
        Up to `max_items` picks in score order, plus duplicate ids.
    """
    picks: list[DigestEntry] = []
    duplicates: list[int] = []
    india_used = 0
    for entry in candidates:
        if _is_similar(entry.title, rejected, rules.fuzzy_threshold):
            duplicates.append(entry.id)
            continue
        if not _qualifies(entry, rules) or len(picks) >= rules.max_items:
            continue
        cooled = _is_similar(entry.title, cooling, rules.fuzzy_threshold)
        if cooled and not entry.is_major_update:
            continue
        if _is_similar(entry.title, [p.title for p in picks], rules.fuzzy_threshold):
            continue
        if entry.india_only:
            if india_used >= rules.india_cap:
                continue
            india_used += 1
        picks.append(replace(entry, is_update=cooled))
    return Selection(tuple(picks), tuple(duplicates))


def _qualifies(entry: DigestEntry, rules: SelectionRules) -> bool:
    return entry.final_score >= rules.min_final and passes_gates(
        entry.usefulness,
        entry.credibility,
        min_useful=rules.min_usefulness,
        min_credible=rules.min_credibility,
    )


def _is_similar(title: str, others: Sequence[str], threshold: int) -> bool:
    wanted = normalise(title)
    return bool(wanted) and any(
        fuzz.token_set_ratio(wanted, normalise(other)) >= threshold for other in others
    )
