"""The Instagram three-step publish and the X "I posted" record (build plan Sections 8 and 10)."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta

from buzztap.clients.instagram import InstagramError
from buzztap.common.clock import Clock, to_iso, utc_now
from buzztap.domain.drafting import Draft, DraftStatus
from buzztap.domain.publishing import Platform, PostStatus
from buzztap.ops.ports import Alerter
from buzztap.publishing.container import ContainerFinisher
from buzztap.publishing.ports import DraftReader, Instagram, PostStore

log = logging.getLogger(__name__)

NOT_OPEN = "That draft was already handled."
DRY_RUN_REPLY = "DRY_RUN is on: nothing was published. Set DRY_RUN=false to post."
NOT_CONFIGURED = "Instagram is disabled: set IG_USER_ID and IG_ACCESS_TOKEN in .env, then restart."
NO_CARD_URL = "The card is not online. Check the Hostinger settings, then tap Regenerate."
QUOTA_USED = "Instagram's daily publishing limit is used up. Try again later."


@dataclass(frozen=True)
class PublishConfig:
    """Switches and timings."""

    dry_run: bool
    configured: bool
    cooldown: timedelta


@dataclass(frozen=True)
class PublisherDeps:
    """Collaborators of the publisher."""

    drafts: DraftReader
    posts: PostStore
    instagram: Instagram
    finisher: ContainerFinisher
    alerts: Alerter


class Publisher:
    """Publishes a draft at most once. Every method returns the message for the owner."""

    def __init__(
        self, deps: PublisherDeps, config: PublishConfig, *, clock: Clock = utc_now
    ) -> None:
        """Every collaborator is injected."""
        self._deps = deps
        self._config = config
        self._clock = clock
        # Drafts being published now, which recovery must leave alone.
        self._active: set[int] = set()
        self._recovering = asyncio.Lock()

    async def publish_instagram(self, draft_id: int) -> str:
        """Publish an approved draft to Instagram.

        Side effects:
            With DRY_RUN off, creates a post, marks the story posted and starts the cooldown.
        """
        draft = self._deps.drafts.get(draft_id)
        refusal = self._refusal(draft)
        if refusal or draft is None:
            return refusal or NOT_OPEN
        # The lock makes a double tap publish once.
        if not self._deps.posts.lock(draft_id):
            return NOT_OPEN
        self._active.add(draft_id)
        try:
            return await self._publish_locked(draft)
        except InstagramError as exc:
            # Only the quota check can end here, before any post exists.
            self._deps.posts.unlock(draft_id)
            message = f"Instagram check failed: {exc}"
            await self._deps.alerts.alert("ig_publish_failed", message)
            return f"❌ {message}"
        finally:
            self._active.discard(draft_id)

    async def posted_on_x(self, draft_id: int) -> str:
        """Record that the owner posted on X, so the topic cools down."""
        draft = self._deps.drafts.get(draft_id)
        if draft is None or draft.status not in (DraftStatus.READY, DraftStatus.POSTED):
            return NOT_OPEN
        until = to_iso(self._clock() + self._config.cooldown)
        if not self._deps.posts.record_shared(draft_id, until):
            return "Already recorded."
        return "✅ Recorded your X post. Similar stories are hidden during the cooldown."

    async def recover(self) -> int:
        """Settle posts left unconfirmed by a crash or a network error.

        Returns:
            How many were settled. Never creates a new container.
        """
        async with self._recovering:
            settled = self._deps.posts.release_orphans(self._active)
            for pending in self._deps.posts.pending():
                if pending.draft_id in self._active:
                    continue
                draft = self._deps.drafts.get(pending.draft_id)
                if draft is None or not pending.container_id:
                    # No container was saved, so nothing can have been published.
                    self._deps.posts.fail(pending.post_id, pending.draft_id, "stopped early")
                    settled += 1
                    continue
                message = await self._deps.finisher.settle(pending, draft)
                if message:
                    await self._deps.alerts.alert(f"publish_recovered_{pending.post_id}", message)
                    settled += 1
            return settled

    def _refusal(self, draft: Draft | None) -> str:
        if draft is None or draft.status is not DraftStatus.READY:
            return NOT_OPEN
        if self._config.dry_run:
            return DRY_RUN_REPLY
        if not self._config.configured:
            return NOT_CONFIGURED
        return "" if draft.card_url else NO_CARD_URL

    async def _publish_locked(self, draft: Draft) -> str:
        if not await self._deps.instagram.has_quota():
            self._deps.posts.unlock(draft.id)
            await self._deps.alerts.alert("ig_quota", QUOTA_USED)
            return QUOTA_USED
        post_id = self._deps.posts.start(draft.id, Platform.INSTAGRAM, PostStatus.PUBLISHING)
        if post_id is None:
            return "This draft already has an Instagram post."
        return await self._deps.finisher.publish_new(post_id, draft)
