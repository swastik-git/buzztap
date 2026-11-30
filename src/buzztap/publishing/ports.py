"""Interfaces the publisher depends on."""

from collections.abc import Collection
from typing import Protocol

from buzztap.clients.instagram import Token
from buzztap.domain.drafting import Draft
from buzztap.domain.publishing import PendingPost, Platform, PostStatus, Published


class DraftReader(Protocol):
    """Reads drafts."""

    def get(self, draft_id: int) -> Draft | None:
        """A draft by id."""
        ...


class PostStore(Protocol):
    """Records posts and holds the publishing lock."""

    def lock(self, draft_id: int) -> bool:
        """Claim a ready draft."""
        ...

    def unlock(self, draft_id: int) -> None:
        """Release a draft."""
        ...

    def start(self, draft_id: int, platform: Platform, status: PostStatus) -> int | None:
        """Record a post, once per draft and platform."""
        ...

    def set_container(self, post_id: int, container_id: str) -> None:
        """Save the container."""
        ...

    def fail(self, post_id: int, draft_id: int, error: str) -> None:
        """Mark a post failed."""
        ...

    def finish(self, result: Published) -> None:
        """Mark everything posted."""
        ...

    def record_shared(self, draft_id: int, cooldown_until: str) -> bool:
        """Record an X share."""
        ...

    def pending(self) -> list[PendingPost]:
        """Unconfirmed posts."""
        ...

    def release_orphans(self, active: Collection[int] = ()) -> int:
        """Reopen drafts locked without a post."""
        ...


class Instagram(Protocol):
    """The Instagram calls."""

    async def has_quota(self) -> bool:
        """Is publishing allowed today?"""
        ...

    async def create_container(self, image_url: str, caption: str, alt_text: str) -> str:
        """Create content."""
        ...

    async def container_status(self, container_id: str) -> str:
        """Processing state."""
        ...

    async def publish(self, container_id: str) -> str:
        """Publish."""
        ...

    async def permalink(self, media_id: str) -> str:
        """Public link."""
        ...

    async def refresh_token(self) -> Token:
        """New long-lived token."""
        ...


class PostHook(Protocol):
    """Told about every confirmed Instagram post (optional n8n hand-off)."""

    async def posted(self, draft: Draft, permalink: str) -> None:
        """Never raise."""
        ...
