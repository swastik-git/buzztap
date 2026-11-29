"""Mask secrets before text leaves the process (logs, alerts, doctor output)."""

import json
import re
from collections.abc import Iterable

MASK = "<redacted>"
# Shorter values are too likely to appear in ordinary text.
_MIN_SECRET_LENGTH = 6

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}"), "<telegram-token>"),
    (re.compile(r"gsk_[A-Za-z0-9]{10,}"), "<groq-key>"),
    (re.compile(r"sk-or-[A-Za-z0-9_-]{10,}"), "<openrouter-key>"),
    (re.compile(r"(access_token=)[^&\s\"']+"), rf"\1{MASK}"),
    (re.compile(r"(/api/push/)[^?\s/\"']+"), rf"\1{MASK}"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._-]{12,}"), rf"\1{MASK}"),
)


class Redactor:
    """Replaces known secret values and common token shapes."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        """Prepare the replacements.

        Args:
            secrets: Exact values to mask, normally `Settings.secret_values()`.
        """
        known = {s for s in secrets if len(s) >= _MIN_SECRET_LENGTH}
        # JSON logs escape quotes and backslashes, so mask the escaped form too.
        known |= {json.dumps(s, ensure_ascii=False)[1:-1] for s in known}
        # Longest first, so a secret that contains another is masked whole.
        self._secrets = sorted(known, key=len, reverse=True)

    def __call__(self, text: str) -> str:
        """Return `text` with secrets masked."""
        for secret in self._secrets:
            text = text.replace(secret, MASK)
        for pattern, replacement in _PATTERNS:
            text = pattern.sub(replacement, text)
        return text
