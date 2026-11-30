"""Interfaces the drafter depends on."""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from buzztap.domain.drafting import Article, Draft, DraftSource, NewDraft, PostCopy
from buzztap.drafting.card import CardText


class DraftStore(Protocol):
    """Stories and drafts."""

    def source(self, news_id: int) -> DraftSource | None:
        """The story, or None if unknown."""
        ...

    def create(self, new: NewDraft) -> Draft:
        """Store a ready draft, superseding earlier ones of the story."""
        ...

    def get(self, draft_id: int) -> Draft | None:
        """A draft by id."""
        ...

    def update(self, draft_id: int, copy: PostCopy, warnings: Sequence[str]) -> Draft | None:
        """Replace a ready draft's text."""
        ...


class ArticleReader(Protocol):
    """Reads article text."""

    async def read(self, headline: str, url: str, domain: str) -> Article:
        """Return the story's text, or an empty article if unavailable."""
        ...


class CardMaker(Protocol):
    """Draws cards."""

    def render(self, card: CardText) -> tuple[Path, str]:
        """Return the file and its relative path."""
        ...


class Uploader(Protocol):
    """Publishes card files."""

    async def upload(self, local: Path, relative: str) -> str:
        """Return the public URL."""
        ...
