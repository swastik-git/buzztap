"""Take an Instagram container from upload to a confirmed post."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

from buzztap.clients.instagram import InstagramError
from buzztap.common.clock import Clock, utc_now
from buzztap.domain.drafting import Draft
from buzztap.domain.publishing import PendingPost, Published
from buzztap.ops.ports import Alerter
from buzztap.publishing.ports import Instagram, PostHook, PostStore

log = logging.getLogger(__name__)

POLL_SECONDS = 3.0
POLL_ATTEMPTS = 20
FINISHED = "FINISHED"
PUBLISHED = "PUBLISHED"
IN_PROGRESS = "IN_PROGRESS"
UNCONFIRMED = (
    "⏳ Instagram did not confirm the post. It will be checked again automatically; "
    "do not post it by hand yet."
)


class ContainerFinisher:
    """The upload, wait, publish and confirm steps."""

    def __init__(
        self,
        posts: PostStore,
        instagram: Instagram,
        alerts: Alerter,
        cooldown: timedelta,
        *,
        hook: PostHook | None = None,
        clock: Clock = utc_now,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        """Every collaborator is injected."""
        self._posts = posts
        self._instagram = instagram
        self._alerts = alerts
        self._cooldown = cooldown
        self._hook = hook
        self._clock = clock
        self._sleep = sleep

    async def publish_new(self, post_id: int, draft: Draft) -> str:
        """Create the container, wait for it and publish it. Returns the owner's message."""
        caption = f"{draft.copy.ig_caption}\n\n{' '.join(draft.copy.hashtags)}".strip()
        try:
            container = await self._instagram.create_container(
                draft.card_url, caption, draft.copy.alt_text
            )
            # Saved before publishing, so a restart checks this container instead of a new one.
            self._posts.set_container(post_id, container)
            status = await self._wait(container)
        except InstagramError as exc:
            # Nothing is public before the publish call, so it is safe to try again.
            return await self._fail(post_id, draft.id, str(exc))
        if status != FINISHED:
            return await self._fail(post_id, draft.id, f"processing ended as {status}")
        return await self._publish(PendingPost(post_id, draft.id, container), draft)

    async def settle(self, pending: PendingPost, draft: Draft) -> str:
        """Resolve an unconfirmed post. Returns a message, or empty if still unknown."""
        try:
            status = await self._instagram.container_status(pending.container_id)
        except InstagramError as exc:
            log.warning("cannot check container: %s", exc)
            return ""
        if status == PUBLISHED:
            return await self._confirm(pending, draft, media_id="")
        if status == FINISHED:
            return await self._publish(pending, draft)
        if status == IN_PROGRESS:
            return ""
        return await self._fail(pending.post_id, draft.id, f"container ended as {status}")

    async def _publish(self, pending: PendingPost, draft: Draft) -> str:
        try:
            media_id = await self._instagram.publish(pending.container_id)
        except InstagramError as exc:
            if exc.certain:
                return await self._fail(pending.post_id, draft.id, str(exc))
            # Unknown outcome: keep the lock; recovery asks Instagram what happened.
            await self._alerts.alert("ig_unconfirmed", f"publish not confirmed: {exc}")
            return UNCONFIRMED
        return await self._confirm(pending, draft, media_id)

    async def _confirm(self, pending: PendingPost, draft: Draft, media_id: str) -> str:
        permalink = ""
        if media_id:
            try:
                permalink = await self._instagram.permalink(media_id)
            except InstagramError as exc:
                log.warning("permalink unavailable: %s", exc)
        until = self._clock() + self._cooldown
        self._posts.finish(Published(pending.post_id, draft.id, media_id, permalink, until))
        if self._hook is not None:
            await self._hook.posted(draft, permalink)
        return f"✅ Posted: {permalink or 'Instagram (link unavailable)'}"

    async def _wait(self, container: str) -> str:
        status = IN_PROGRESS
        for attempt in range(POLL_ATTEMPTS):
            status = await self._instagram.container_status(container)
            if status != IN_PROGRESS:
                break
            if attempt < POLL_ATTEMPTS - 1:
                await self._sleep(POLL_SECONDS)
        return status

    async def _fail(self, post_id: int, draft_id: int, reason: str) -> str:
        self._posts.fail(post_id, draft_id, reason)
        await self._alerts.alert("ig_publish_failed", f"Instagram publish failed: {reason}")
        return f"❌ Instagram publish failed: {reason}. The draft is open again."
