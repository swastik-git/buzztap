"""Button taps. Callback data comes from the network, so it is validated strictly."""

import re
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any, Protocol

from buzztap.common.clock import Clock, utc_now
from buzztap.digest.formatting import DISLIKE, DRAFT, LIKE, SKIP_ALL
from buzztap.domain.drafting import EditField
from buzztap.telegram_bot.ports import ButtonStore
from buzztap.telegram_bot.preview import APPROVE, EDIT_IG, EDIT_X, POSTED_ON_X, REGENERATE, REJECT

_ACTIONS = "|".join(
    [DRAFT, LIKE, DISLIKE, SKIP_ALL, APPROVE, POSTED_ON_X, REGENERATE, EDIT_IG, EDIT_X, REJECT]
)
_DATA_RE = re.compile(rf"^({_ACTIONS}):([1-9]\d{{0,11}})$")
UNKNOWN_BUTTON = "This button is not recognised."
PUBLISH_LATER = "Publishing arrives in Phase 4."

Followup = Callable[[], Coroutine[Any, Any, None]]


@dataclass(frozen=True)
class Reaction:
    """The instant answer to a tap, and slow work to do afterwards."""

    text: str
    followup: Followup | None = None


class DraftActions(Protocol):
    """Slow draft operations."""

    async def draft(self, news_id: int) -> None:
        """Draft a story."""
        ...

    async def regenerate(self, draft_id: int) -> None:
        """Draft again."""
        ...

    async def reject(self, draft_id: int) -> None:
        """Reject a draft."""
        ...

    async def ask_edit(self, draft_id: int, field: EditField) -> None:
        """Ask for new text."""
        ...


class Callbacks:
    """Turns a button tap into a stored decision or background work."""

    def __init__(self, store: ButtonStore, drafts: DraftActions, clock: Clock = utc_now) -> None:
        """`store` records votes and rejections; `drafts` does the slow work."""
        self._store = store
        self._clock = clock
        self._drafting: dict[str, tuple[str, Callable[[int], Followup]]] = {
            DRAFT: ("Drafting…", lambda n: lambda: drafts.draft(n)),
            REGENERATE: ("Writing again…", lambda n: lambda: drafts.regenerate(n)),
            REJECT: ("Rejecting…", lambda n: lambda: drafts.reject(n)),
            EDIT_IG: (
                "Send the new caption",
                lambda n: lambda: drafts.ask_edit(n, EditField.INSTAGRAM),
            ),
            EDIT_X: ("Send the new text", lambda n: lambda: drafts.ask_edit(n, EditField.X)),
        }

    def handle(self, data: str) -> Reaction:
        """Apply a button tap.

        Args:
            data: Callback data such as `up:12`.

        Returns:
            The answer shown at once (under Telegram's 200 characters) and any follow-up.
        """
        match = _DATA_RE.match(data)
        if not match:
            return Reaction(UNKNOWN_BUTTON)
        action, target = match.group(1), int(match.group(2))
        if action in self._drafting:
            text, make = self._drafting[action]
            return Reaction(text, make(target))
        if action in (APPROVE, POSTED_ON_X):
            return Reaction(PUBLISH_LATER)
        if action == SKIP_ALL:
            count = self._store.reject_digest(target, self._clock())
            return Reaction(f"Skipped {count} stories." if count else "Nothing left to skip.")
        value = 1 if action == LIKE else -1
        if not self._store.vote(target, value, self._clock()):
            return Reaction("That story is no longer stored.")
        return Reaction("Saved 👍" if value == 1 else "Saved 👎")
