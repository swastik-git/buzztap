from buzztap.domain.drafting import DraftStatus, NewDraft, PostCopy
from buzztap.storage.drafts import SqliteDraftStore
from tests.news_factory import add_story, status_of

COPY = PostCopy("x", "ig", ("#AI",), "title", "sub", "alt")


def new_draft(news_id: int) -> NewDraft:
    return NewDraft(news_id, COPY, "card.jpg", "", "model", ("check",))


def test_source_comes_from_the_story(database, clock):
    news_id = add_story(database, clock, "A story", published_at=clock())
    source = SqliteDraftStore(database, clock).source(news_id)
    assert (source.title, source.publisher, source.language) == ("A story", "example.com", "en")
    assert source.published_at == clock() and not source.in_hindi
    assert SqliteDraftStore(database).source(999) is None


def test_new_drafts_supersede_old_ones(database, clock):
    news_id = add_story(database, clock, "A story")
    store = SqliteDraftStore(database, clock)
    first = store.create(new_draft(news_id))
    second = store.create(new_draft(news_id))
    assert store.get(first.id).status is DraftStatus.SUPERSEDED
    assert second.copy == COPY and second.warnings == ("check",)
    assert status_of(database, news_id) == "DRAFTED"
    assert store.update(first.id, COPY, ()) is None
    assert store.get(999) is None


def test_edit_notes(database):
    store = SqliteDraftStore(database)
    assert store.pending_edit(5) == ""
    store.remember_edit(5, "3:ig")
    assert store.pending_edit(5) == "3:ig"


def test_rejecting_keeps_a_posted_story(database, clock):
    news_id = add_story(database, clock, "A story")
    store = SqliteDraftStore(database, clock)
    draft = store.create(new_draft(news_id))
    database.conn.execute("UPDATE news SET status = 'POSTED' WHERE id = ?", (news_id,))
    assert store.reject(draft.id, clock())
    assert status_of(database, news_id) == "POSTED"
