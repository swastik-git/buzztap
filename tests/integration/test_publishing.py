"""The publisher with real storage and a fake Instagram."""

import asyncio
from datetime import timedelta

import pytest

from buzztap.clients.instagram import InstagramError
from buzztap.domain.drafting import DraftStatus, NewDraft, PostCopy
from buzztap.domain.news import NewsStatus
from buzztap.publishing.container import UNCONFIRMED, ContainerFinisher
from buzztap.publishing.service import (
    DRY_RUN_REPLY,
    NO_CARD_URL,
    NOT_CONFIGURED,
    NOT_OPEN,
    QUOTA_USED,
    PublishConfig,
    Publisher,
    PublisherDeps,
)
from buzztap.storage.digests import SqliteDigestStore
from buzztap.storage.drafts import SqliteDraftStore
from buzztap.storage.posts import SqlitePostStore
from tests.news_factory import add_story, status_of

COPY = PostCopy("x", "caption", ("#AI",), "title", "sub", "alt")
DAY = timedelta(hours=24)


class FakeInstagram:
    """Scripted replies; records every publishing call."""

    def __init__(self, statuses=("FINISHED",), publish=("media-1",), quota=True):
        self.statuses = list(statuses)
        self.publish_results = list(publish)
        self.quota = quota
        self.containers: list[str] = []
        self.published: list[str] = []
        self.gate: asyncio.Event | None = None

    async def has_quota(self):
        if isinstance(self.quota, Exception):
            raise self.quota
        return self.quota

    async def create_container(self, image_url, caption, alt_text):
        self.containers.append(caption)
        if self.gate:
            await self.gate.wait()
        return f"c{len(self.containers)}"

    async def container_status(self, container_id):
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        if isinstance(status, Exception):
            raise status
        return status

    async def publish(self, container_id):
        self.published.append(container_id)
        result = self.publish_results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    async def permalink(self, media_id):
        return f"https://instagram.example/p/{media_id}"


class FakeAlerter:
    def __init__(self):
        self.keys: list[str] = []

    async def alert(self, key, text, *, silent=False):
        self.keys.append(key)
        return True


class Hook:
    def __init__(self):
        self.links: list[str] = []

    async def posted(self, draft, permalink):
        self.links.append(permalink)


async def no_sleep(seconds):
    return None


@pytest.fixture
def world(database, clock):
    def build(instagram=None, dry_run=False, configured=True):
        instagram = instagram or FakeInstagram()
        posts, drafts, alerts, hook = (
            SqlitePostStore(database, clock),
            SqliteDraftStore(database, clock),
            FakeAlerter(),
            Hook(),
        )
        finisher = ContainerFinisher(
            posts, instagram, alerts, DAY, hook=hook, clock=clock, sleep=no_sleep
        )
        publisher = Publisher(
            PublisherDeps(drafts, posts, instagram, finisher, alerts),
            PublishConfig(dry_run, configured, DAY),
            clock=clock,
        )
        return publisher, instagram, alerts, hook

    return build


def make_draft(database, clock, card_url="https://media.example/c.jpg", title="A story"):
    news_id = add_story(database, clock, title, status=NewsStatus.SHORTLISTED)
    new = NewDraft(news_id, COPY, "c.jpg", card_url, "m")
    return news_id, SqliteDraftStore(database, clock).create(new).id


def posts_of(database):
    rows = database.conn.execute("SELECT * FROM posts ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def draft_status(database, draft_id):
    return SqliteDraftStore(database).get(draft_id).status


def run(coroutine):
    return asyncio.run(coroutine)


def test_publishes_once_and_starts_the_cooldown(world, database, clock):
    news_id, draft_id = make_draft(database, clock)
    publisher, instagram, _, hook = world(FakeInstagram(statuses=("IN_PROGRESS", "FINISHED")))
    message = run(publisher.publish_instagram(draft_id))
    assert message == "✅ Posted: https://instagram.example/p/media-1"
    assert run(publisher.publish_instagram(draft_id)) == NOT_OPEN
    assert instagram.published == ["c1"] and instagram.containers == ["caption\n\n#AI"]
    [post] = posts_of(database)
    assert (post["status"], post["container_id"], post["external_id"]) == (
        "POSTED",
        "c1",
        "media-1",
    )
    assert post["cooldown_until"] == "2026-12-02T12:00:00Z"
    assert status_of(database, news_id) == "POSTED"
    assert draft_status(database, draft_id) is DraftStatus.POSTED
    assert hook.links == ["https://instagram.example/p/media-1"]
    assert SqliteDigestStore(database).cooling_titles(clock()) == ["A story"]


def test_a_double_tap_publishes_exactly_once(world, database, clock):
    _, draft_id = make_draft(database, clock)
    publisher, instagram, _, _ = world()

    async def double_tap():
        instagram.gate = asyncio.Event()
        first = asyncio.create_task(publisher.publish_instagram(draft_id))
        await asyncio.sleep(0)
        second = await publisher.publish_instagram(draft_id)
        # Recovery running during a publish must leave it alone.
        assert await publisher.recover() == 0
        instagram.gate.set()
        return await first, second

    first, second = run(double_tap())
    assert first.startswith("✅") and second == NOT_OPEN
    assert len(instagram.containers) == 1 and instagram.published == ["c1"]


@pytest.mark.parametrize(
    ("options", "card_url", "expected"),
    [
        ({"dry_run": True}, "https://m/c.jpg", DRY_RUN_REPLY),
        ({"configured": False}, "https://m/c.jpg", NOT_CONFIGURED),
        ({}, "", NO_CARD_URL),
    ],
)
def test_refusals_change_nothing(world, database, clock, options, card_url, expected):
    _, draft_id = make_draft(database, clock, card_url)
    publisher, instagram, _, _ = world(**options)
    assert run(publisher.publish_instagram(draft_id)) == expected
    assert instagram.containers == [] and posts_of(database) == []
    assert draft_status(database, draft_id) is DraftStatus.READY


@pytest.mark.parametrize("quota", [False, InstagramError("down")])
def test_quota_problems_reopen_the_draft(world, database, clock, quota):
    _, draft_id = make_draft(database, clock)
    publisher, instagram, alerts, _ = world(FakeInstagram(quota=quota))
    message = run(publisher.publish_instagram(draft_id))
    assert message == QUOTA_USED or "check failed" in message
    assert alerts.keys and instagram.containers == []
    assert draft_status(database, draft_id) is DraftStatus.READY


@pytest.mark.parametrize(
    "instagram",
    [
        FakeInstagram(statuses=("ERROR",)),
        FakeInstagram(statuses=("IN_PROGRESS",)),
        FakeInstagram(statuses=(InstagramError("x"),)),
        FakeInstagram(publish=(InstagramError("rejected"),)),
    ],
)
def test_certain_failures_reopen_the_draft(world, database, clock, instagram):
    news_id, draft_id = make_draft(database, clock)
    publisher, _, alerts, _ = world(instagram)
    assert run(publisher.publish_instagram(draft_id)).startswith("❌")
    assert posts_of(database)[0]["status"] == "FAILED"
    assert draft_status(database, draft_id) is DraftStatus.READY
    assert status_of(database, news_id) == "DRAFTED" and "ig_publish_failed" in alerts.keys


def unconfirmed(world, database, clock):
    _, draft_id = make_draft(database, clock)
    lost = InstagramError("timeout", certain=False)
    publisher, instagram, _, _ = world(FakeInstagram(publish=(lost, "media-2")))
    assert run(publisher.publish_instagram(draft_id)) == UNCONFIRMED
    assert draft_status(database, draft_id) is DraftStatus.PUBLISHING
    assert run(publisher.publish_instagram(draft_id)) == NOT_OPEN
    return publisher, instagram, draft_id


def test_recovery_finds_a_post_that_did_go_out(world, database, clock):
    publisher, instagram, draft_id = unconfirmed(world, database, clock)
    instagram.statuses = ["PUBLISHED"]
    assert run(publisher.recover()) == 1
    assert instagram.published == ["c1"] and len(instagram.containers) == 1
    assert posts_of(database)[0]["status"] == "POSTED"
    assert draft_status(database, draft_id) is DraftStatus.POSTED


def test_recovery_publishes_the_same_container(world, database, clock):
    publisher, instagram, _ = unconfirmed(world, database, clock)
    instagram.statuses = ["FINISHED"]
    assert run(publisher.recover()) == 1
    assert instagram.published == ["c1", "c1"] and len(instagram.containers) == 1
    assert posts_of(database)[0]["external_id"] == "media-2"


@pytest.mark.parametrize("status", ["IN_PROGRESS", InstagramError("down")])
def test_recovery_waits_while_unknown(world, database, clock, status):
    publisher, instagram, draft_id = unconfirmed(world, database, clock)
    instagram.statuses = [status]
    assert run(publisher.recover()) == 0
    assert draft_status(database, draft_id) is DraftStatus.PUBLISHING


def test_recovery_reopens_expired_and_orphaned_drafts(world, database, clock):
    publisher, instagram, draft_id = unconfirmed(world, database, clock)
    instagram.statuses = ["EXPIRED"]
    _, orphan = make_draft(database, clock, title="Another")
    SqlitePostStore(database).lock(orphan)
    _, early = make_draft(database, clock, title="Third")
    posts = SqlitePostStore(database)
    posts.lock(early)
    posts.start(early, "IG", "PUBLISHING")
    assert run(publisher.recover()) == 3
    for each in (draft_id, orphan, early):
        assert draft_status(database, each) is DraftStatus.READY


def test_database_refuses_a_second_live_post(database, clock):
    _, draft_id = make_draft(database, clock)
    posts = SqlitePostStore(database, clock)
    first = posts.start(draft_id, "IG", "PUBLISHING")
    assert first and posts.start(draft_id, "IG", "PUBLISHING") is None
    posts.fail(first, draft_id, "x")
    assert posts.start(draft_id, "IG", "PUBLISHING")
    assert posts.start(999, "IG", "PUBLISHING") is None


def test_posted_on_x(world, database, clock):
    news_id, draft_id = make_draft(database, clock)
    publisher, _, _, _ = world(dry_run=True)
    assert run(publisher.posted_on_x(draft_id)).startswith("✅")
    assert run(publisher.posted_on_x(draft_id)) == "Already recorded."
    assert run(publisher.posted_on_x(999)) == NOT_OPEN
    assert posts_of(database)[0]["status"] == "SHARED_LINK"
    assert status_of(database, news_id) == "POSTED"
    # Rejecting afterwards closes the draft but the story stays posted.
    assert SqliteDraftStore(database, clock).reject(draft_id, clock())
    assert status_of(database, news_id) == "POSTED"
