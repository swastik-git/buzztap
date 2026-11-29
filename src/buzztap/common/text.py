"""Text cleaning for matching and comparison."""

import html
import re
import unicodedata

_TAG_RE = re.compile(r"<[^>]*>")
# Letters, marks and numbers. Marks matter: Indian scripts write vowels with them.
_WORD_CATEGORIES = ("L", "M", "N")


def collapse_spaces(text: str) -> str:
    """Turn every run of whitespace into one space."""
    return " ".join(text.split())


def strip_html(text: str) -> str:
    """Remove tags and decode entities."""
    return collapse_spaces(html.unescape(_TAG_RE.sub(" ", text)))


def normalise(text: str) -> str:
    """Lower case, punctuation removed and whitespace collapsed (build plan Section 8)."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    kept = (c if unicodedata.category(c)[0] in _WORD_CATEGORIES else " " for c in folded)
    return collapse_spaces("".join(kept))
