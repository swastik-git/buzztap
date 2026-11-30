from buzztap.domain.drafting import DraftStatus, NewDraft, PostCopy
from buzztap.domain.publishing import Platform, PostStatus, Published
from buzztap.storage.drafts import SqliteDraftStore
from buzztap.storage.posts import SqlitePostStore
from tests.news_factory import add_story, status_of

COPY = PostCopy("x", "ig", (), "title", "sub", "alt")


def draft(database, clock, title="A story"):
    news_id = add_story(database, clock, title)
    store = SqliteDraftStore(database, clock)
    return news_id, store.create(NewDraft(news_id, COPY, "", "", "m")).id


def test_only_one_lock_and_one_live_post(database, clock):
    _, draft_id = draft(database, clock)
    posts = SqlitePostStore(database, clock)
    assert posts.lock(draft_id) and not posts.lock(draft_id)
    post_id = posts.start(draft_id, Platform.INSTAGRAM, PostStatus.PUBLISHING)
    assert post_id and posts.start(draft_id, Platform.INSTAGRAM, PostStatus.PUBLISHING) is None
    posts.set_container(post_id, "c1")
    assert [(p.post_id, p.container_id) for p in posts.pending()] == [(post_id, "c1")]
    posts.fail(post_id, draft_id, "no")
    assert posts.pending() == [] and posts.lock(draft_id)


def test_finish_marks_everything_posted(database, clock):
    news_id, draft_id = draft(database, clock)
    posts = SqlitePostStore(database, clock)
    posts.lock(draft_id)
    post_id = posts.start(draft_id, Platform.INSTAGRAM, PostStatus.PUBLISHING)
    posts.finish(Published(post_id, draft_id, "m1", "https://p", clock()))
    assert SqliteDraftStore(database).get(draft_id).status is DraftStatus.POSTED
    assert status_of(database, news_id) == "POSTED"


def test_orphaned_locks_are_released_unless_active(database, clock):
    _, first = draft(database, clock, "One")
    _, second = draft(database, clock, "Two")
    posts = SqlitePostStore(database, clock)
    posts.lock(first)
    posts.lock(second)
    assert posts.release_orphans(active={second}) == 1
    assert posts.lock(first) and not posts.lock(second)


def test_x_share_marks_the_story_posted(database, clock):
    news_id, draft_id = draft(database, clock)
    posts = SqlitePostStore(database, clock)
    assert posts.record_shared(draft_id, "2026-12-02T12:00:00Z")
    assert not posts.record_shared(draft_id, "2026-12-02T12:00:00Z")
    assert status_of(database, news_id) == "POSTED"
