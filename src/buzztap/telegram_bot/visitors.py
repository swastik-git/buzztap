"""Tell the owner, through the Ops bot, about each new person who messages the News bot.

Visitors get no reply and no access. Their names are untrusted text.
"""

import logging
import unicodedata

from buzztap.common.text import collapse_spaces
from buzztap.domain.control import Visitor
from buzztap.ops.ports import MessageSender
from buzztap.telegram_bot.ports import VisitorStore

log = logging.getLogger(__name__)

MAX_NAME_CHARS = 64


def clean_name(text: str) -> str:
    """One short line without control or direction-changing characters."""
    visible = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in text)
    return collapse_spaces(visible)[:MAX_NAME_CHARS]


def notice(visitor: Visitor, total: int) -> str:
    """The Ops bot message."""
    handle = f" (@{visitor.username})" if visitor.username else ""
    return (
        f"👤 New person on the BuzzTap bot: {visitor.name or 'no name'}{handle}\n"
        f"Total so far: {total}. They cannot see or control anything."
    )


class VisitorWatch:
    """One message per person; a failed one is tried again at their next message."""

    def __init__(self, store: VisitorStore, sender: MessageSender, chat_id: str) -> None:
        """`sender` is the Ops bot and `chat_id` the owner."""
        self._store = store
        self._sender = sender
        self._chat_id = chat_id

    async def seen(self, user_id: int, name: str, username: str) -> None:
        """Record a message from someone who is not the owner."""
        visitor = Visitor(user_id, clean_name(name), clean_name(username))
        if not self._store.needs_notice(visitor):
            return
        text = notice(visitor, self._store.total())
        if await self._sender.send_message(self._chat_id, text):
            self._store.mark_notified(user_id)
            log.info("new visitor reported")
