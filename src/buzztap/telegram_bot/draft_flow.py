"""What happens after a draft button is tapped. These run in the background."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from buzztap.common.clock import Clock, utc_now
from buzztap.domain.drafting import Draft, EditField
from buzztap.drafting.service import DraftError
from buzztap.telegram_bot.preview import PreviewSender, send_preview

log = logging.getLogger(__name__)

EDIT_PROMPTS = {
    EditField.INSTAGRAM: "Reply to this message with the new Instagram caption.",
    EditField.X: "Reply to this message with the new X text (270 characters at most).",
}


class DraftMaker(Protocol):
    """Creates and changes drafts."""

    async def create(self, news_id: int) -> Draft:
        """Draft a story."""
        ...

    async def regenerate(self, draft_id: int) -> Draft:
        """Draft again."""
        ...

    def edit(self, draft_id: int, field: EditField, text: str) -> Draft:
        """Replace one text."""
        ...


class DraftNotes(Protocol):
    """Rejections and pending edits."""

    def reject(self, draft_id: int, now: datetime) -> bool:
        """Reject a draft."""
        ...

    def remember_edit(self, message_id: int, value: str) -> None:
        """Remember what a prompt is about."""
        ...

    def pending_edit(self, message_id: int) -> str:
        """What a prompt is about."""
        ...


class ChatSender(PreviewSender, Protocol):
    """Everything the flow sends."""

    async def send_message(self, chat_id: str, text: str, *, silent: bool = False) -> bool:
        """Send plain text."""
        ...

    async def send_prompt(self, chat_id: str, text: str) -> int | None:
        """Ask for a reply."""
        ...


@dataclass(frozen=True)
class FlowDeps:
    """Collaborators of the flow."""

    drafter: DraftMaker
    notes: DraftNotes
    sender: ChatSender
    chat_id: str
    note: str = ""  # why posting is off, shown under each preview


class DraftFlow:
    """Draft, regenerate, edit and reject, with a message for every outcome."""

    def __init__(self, deps: FlowDeps, clock: Clock = utc_now) -> None:
        """Every collaborator is injected."""
        self._deps = deps
        self._clock = clock
        self._busy: set[str] = set()

    async def draft(self, news_id: int) -> None:
        """Draft a story and show the preview. A double tap drafts once."""
        await self._once(f"news:{news_id}", lambda: self._deps.drafter.create(news_id))

    async def regenerate(self, draft_id: int) -> None:
        """Write the same story again."""
        await self._once(f"draft:{draft_id}", lambda: self._deps.drafter.regenerate(draft_id))

    async def reject(self, draft_id: int) -> None:
        """Reject a draft and its story."""
        rejected = self._deps.notes.reject(draft_id, self._clock())
        text = "❌ Rejected." if rejected else "That draft is no longer open."
        await self._tell(text)

    async def ask_edit(self, draft_id: int, field: EditField) -> None:
        """Ask the owner to reply with new text."""
        message_id = await self._deps.sender.send_prompt(self._deps.chat_id, EDIT_PROMPTS[field])
        if message_id is not None:
            self._deps.notes.remember_edit(message_id, f"{draft_id}:{field.value}")

    async def apply_edit(self, prompt_id: int, text: str) -> None:
        """Use a reply to a prompt as the new text; other replies are ignored."""
        note = self._deps.notes.pending_edit(prompt_id)
        if not note:
            return
        draft_id, _, field = note.partition(":")
        try:
            draft = self._deps.drafter.edit(int(draft_id), EditField(field), text)
        except DraftError as exc:
            await self._tell(str(exc))
            return
        await self._show(draft)

    async def _once(self, key: str, make: Callable[[], Awaitable[Draft]]) -> None:
        if key in self._busy:
            return
        self._busy.add(key)
        try:
            await self._show(await make())
        except DraftError as exc:
            await self._tell(str(exc))
        except Exception:  # the owner must hear about any failure
            log.error("drafting failed", exc_info=True)
            await self._tell("Drafting failed. Try again; the details are in the log.")
        finally:
            self._busy.discard(key)

    async def _show(self, draft: Draft) -> None:
        sent = await send_preview(
            self._deps.sender, self._deps.chat_id, draft, note=self._deps.note
        )
        if not sent:
            log.warning("preview not delivered", extra={"draft_id": draft.id})

    async def _tell(self, text: str) -> None:
        await self._deps.sender.send_message(self._deps.chat_id, text)
