from datetime import timedelta

from buzztap.domain.drafting import NewDraft, PostCopy
from buzztap.storage.drafts import SqliteDraftStore
from buzztap.storage.maintenance import DayCounts, OldCard, SqliteMaintenanceStore
from tests.news_factory import add_story

COPY = PostCopy("x", "ig", (), "title", "sub", "alt")


def test_counts_and_old_cards(database, clock):
    news_id = add_story(database, clock, "A story")
    drafts = SqliteDraftStore(database, clock)
    draft = drafts.create(NewDraft(news_id, COPY, "c.jpg", "", "m"))
    store = SqliteMaintenanceStore(database)
    start = clock() - timedelta(hours=1)
    assert store.day_counts(start) == DayCounts(items=1, digests=0, drafts=1, posts=0)
    assert store.old_cards(start) == []
    later = clock() + timedelta(hours=1)
    assert store.old_cards(later) == [OldCard(draft.id, "c.jpg", "")]
    store.forget_card(draft.id, path=True, url=True)
    assert store.old_cards(later) == []
