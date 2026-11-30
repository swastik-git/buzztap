"""Create, regenerate and edit drafts."""

import asyncio
import logging
from dataclasses import dataclass, replace

from buzztap.clients.media import UploadError
from buzztap.common.clock import Clock, utc_now
from buzztap.domain.drafting import (
    Draft,
    DraftSource,
    DraftStatus,
    EditField,
    NewDraft,
    PostCopy,
)
from buzztap.domain.news import NewsStatus
from buzztap.drafting.card import CardText
from buzztap.drafting.copy_rules import clean_caption, clean_x_text
from buzztap.drafting.ports import CardMaker, DraftStore, Uploader
from buzztap.drafting.writer import CopyWriter
from buzztap.ops.ports import Alerter

log = logging.getLogger(__name__)

DRAFTABLE = (NewsStatus.SCORED, NewsStatus.SHORTLISTED, NewsStatus.DRAFTED)
NOT_UPLOADED_WARNING = "The card was not uploaded, so Instagram cannot fetch it yet."


class DraftError(RuntimeError):
    """A draft cannot be made or changed; the message is shown to the owner."""


@dataclass(frozen=True)
class Studio:
    """The drafter's collaborators."""

    store: DraftStore
    writer: CopyWriter
    cards: CardMaker
    uploader: Uploader | None  # None in dry-run mode: nothing is uploaded
    alerts: Alerter


class Drafter:
    """Turns stories into drafts."""

    def __init__(self, studio: Studio, clock: Clock = utc_now) -> None:
        """Every collaborator is injected."""
        self._studio = studio
        self._clock = clock

    async def create(self, news_id: int) -> Draft:
        """Write text and a card for a story.

        Calling it again (Regenerate) replaces the earlier ready draft.

        Raises:
            DraftError: The story is unknown or finished, or the card cannot be drawn.
        """
        source = self._draftable(news_id)
        written = await self._studio.writer.write(source)
        card_path, card_url, card_warnings = await self._make_card(source, written.copy)
        draft = self._studio.store.create(
            NewDraft(
                news_id=news_id,
                copy=written.copy,
                card_path=card_path,
                card_url=card_url,
                model_used=written.model,
                warnings=(*written.warnings, *card_warnings),
                source_url=written.source_url,
            )
        )
        log.info("draft created", extra={"news_id": news_id, "model": written.model})
        return draft

    async def regenerate(self, draft_id: int) -> Draft:
        """Write the story again.

        Raises:
            DraftError: The draft is not open for changes.
        """
        return await self.create(self._ready(draft_id).news_id)

    def edit(self, draft_id: int, field: EditField, text: str) -> Draft:
        """Replace one text with the owner's words, still within the platform limits.

        Raises:
            DraftError: The draft is not open for changes or the text is empty.
        """
        draft = self._ready(draft_id)
        if not text.strip():
            raise DraftError("The new text is empty.")
        if field is EditField.X:
            copy = replace(draft.copy, x_text=clean_x_text(text))
        else:
            source = self._studio.store.source(draft.news_id)
            publisher = source.publisher if source else ""
            copy = replace(draft.copy, ig_caption=clean_caption(text, publisher))
        updated = self._studio.store.update(draft_id, copy, draft.warnings)
        if updated is None:
            raise DraftError("That draft can no longer be changed.")
        return updated

    def _draftable(self, news_id: int) -> DraftSource:
        source = self._studio.store.source(news_id)
        if source is None:
            raise DraftError("That story is no longer stored.")
        if source.status not in DRAFTABLE:
            raise DraftError(f"That story is {source.status.lower()} and cannot be drafted.")
        return source

    def _ready(self, draft_id: int) -> Draft:
        draft = self._studio.store.get(draft_id)
        if draft is None or draft.status is not DraftStatus.READY:
            raise DraftError("That draft is no longer open. Use the newest preview.")
        return draft

    async def _make_card(self, source: DraftSource, copy: PostCopy) -> tuple[str, str, list[str]]:
        """Draw and, outside dry-run mode, upload the card."""
        card = CardText(
            copy.card_title,
            copy.card_sub,
            source.publisher or "publisher",
            source.published_at or self._clock(),
            copy.card_points,
        )
        try:
            path, relative = await asyncio.to_thread(self._studio.cards.render, card)
        except OSError as exc:
            raise DraftError(f"The image card could not be made: {exc}") from exc
        if self._studio.uploader is None:
            return str(path), "", []
        try:
            return str(path), await self._studio.uploader.upload(path, relative), []
        except UploadError as exc:
            await self._studio.alerts.alert("upload_failed", str(exc))
            return str(path), "", [NOT_UPLOADED_WARNING]
