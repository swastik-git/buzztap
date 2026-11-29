"""Case-insensitive whole-phrase matching."""

import re
from collections.abc import Iterable

from buzztap.common.text import collapse_spaces


def compile_phrase(phrase: str) -> re.Pattern[str]:
    """Match a phrase only as whole words.

    A boundary is required only next to a letter or digit, so symbols such as the rupee sign
    still match inside `₹500`, and `make.com` matches before a full stop.
    """
    cleaned = collapse_spaces(phrase)
    start = r"(?<!\w)" if cleaned[0].isalnum() else ""
    end = r"(?!\w)" if cleaned[-1].isalnum() else ""
    return re.compile(f"{start}{re.escape(cleaned)}{end}", re.IGNORECASE)


class PhraseMatcher:
    """Finds which of a fixed set of phrases a text contains."""

    def __init__(self, phrases: Iterable[str]) -> None:
        """Compile every phrase once."""
        self._patterns = [(p, compile_phrase(p)) for p in dict.fromkeys(phrases) if p.strip()]

    def find(self, text: str) -> list[str]:
        """Return the phrases found, in configuration order."""
        cleaned = collapse_spaces(text)
        return [phrase for phrase, pattern in self._patterns if pattern.search(cleaned)]

    def matches(self, text: str) -> bool:
        """True if any phrase is found."""
        cleaned = collapse_spaces(text)
        return any(pattern.search(cleaned) for _, pattern in self._patterns)
