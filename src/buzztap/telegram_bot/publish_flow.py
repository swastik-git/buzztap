"""What happens after a publish button is tapped. These run in the background."""

import logging
from collections.abc import Awaitable
from typing import Protocol

from buzztap.ops.ports import MessageSender

log = logging.getLogger(__name__)

PUBLISH_CRASHED = "Publishing hit an error. It will be checked automatically; see the log."


class Publishes(Protocol):
    """Publishes drafts and answers with a message."""

    async def publish_instagram(self, draft_id: int) -> str:
        """Publish to Instagram."""
        ...

    async def posted_on_x(self, draft_id: int) -> str:
        """Record an X post."""
        ...


class PublishFlow:
    """Runs a publish action and tells the owner the result."""

    def __init__(self, publisher: Publishes, sender: MessageSender, chat_id: str) -> None:
        """Every collaborator is injected."""
        self._publisher = publisher
        self._sender = sender
        self._chat_id = chat_id

    async def approve(self, draft_id: int) -> None:
        """Publish to Instagram."""
        await self._report(self._publisher.publish_instagram(draft_id))

    async def posted_on_x(self, draft_id: int) -> None:
        """Record the owner's X post."""
        await self._report(self._publisher.posted_on_x(draft_id))

    async def _report(self, action: Awaitable[str]) -> None:
        try:
            message = await action
        except Exception:  # the owner must hear about any failure
            log.error("publishing failed", exc_info=True)
            message = PUBLISH_CRASHED
        await self._sender.send_message(self._chat_id, message)
