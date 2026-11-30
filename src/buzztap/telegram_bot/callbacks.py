"""Button taps. Callback data comes from the network, so it is validated strictly."""

import re

from buzztap.common.clock import Clock, utc_now
from buzztap.digest.formatting import DISLIKE, DRAFT, LIKE, SKIP_ALL
from buzztap.telegram_bot.ports import ButtonStore

_DATA_RE = re.compile(rf"^({DRAFT}|{LIKE}|{DISLIKE}|{SKIP_ALL}):([1-9]\d{{0,11}})$")
UNKNOWN_BUTTON = "This button is not recognised."
DRAFT_LATER = "Drafting arrives in Phase 3."


class Callbacks:
    """Turns a button tap into a stored decision and a short answer."""

    def __init__(self, store: ButtonStore, clock: Clock = utc_now) -> None:
        """`store` records votes and rejections."""
        self._store = store
        self._clock = clock

    def handle(self, data: str) -> str:
        """Apply a button tap.

        Args:
            data: Callback data such as `up:12`.

        Returns:
            The text shown to the owner (under Telegram's 200 characters).
        """
        match = _DATA_RE.match(data)
        if not match:
            return UNKNOWN_BUTTON
        action, target = match.group(1), int(match.group(2))
        if action == DRAFT:
            return DRAFT_LATER
        if action == SKIP_ALL:
            count = self._store.reject_digest(target, self._clock())
            return f"Skipped {count} stories." if count else "Nothing left to skip."
        value = 1 if action == LIKE else -1
        if not self._store.vote(target, value, self._clock()):
            return "That story is no longer stored."
        return "Saved 👍" if value == 1 else "Saved 👎"
