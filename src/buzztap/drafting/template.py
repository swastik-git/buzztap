"""A plain draft used when no model is available (build plan Section 6)."""

from collections.abc import Sequence

from buzztap.domain.drafting import DraftSource, PostCopy
from buzztap.drafting.copy_rules import (
    MAX_ALT_CHARS,
    MAX_CARD_SUB_CHARS,
    MAX_CARD_TITLE_CHARS,
    MAX_X_CHARS,
    clean_caption,
    clean_hashtags,
    shorten,
)

TEMPLATE_WARNING = "Basic template: it repeats the headline. Rewrite it before posting."
_READ_MORE_EN = "Read the full story at {publisher}"
_READ_MORE_HI = "पूरी खबर पढ़ें: {publisher}"


def template_copy(source: DraftSource, hashtags: Sequence[str]) -> PostCopy:
    """Build a draft from the headline and publisher."""
    publisher = source.publisher or "the publisher"
    via = f" (via {publisher})"
    return PostCopy(
        x_text=shorten(source.title, MAX_X_CHARS - len(via)) + via,
        ig_caption=clean_caption(source.title, publisher),
        hashtags=clean_hashtags(hashtags),
        card_title=shorten(source.title, MAX_CARD_TITLE_CHARS),
        card_sub=shorten(
            (_READ_MORE_HI if source.in_hindi else _READ_MORE_EN).format(publisher=publisher),
            MAX_CARD_SUB_CHARS,
        ),
        alt_text=shorten(source.title, MAX_ALT_CHARS),
    )
