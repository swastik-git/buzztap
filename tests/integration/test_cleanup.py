import asyncio

import pytest

from buzztap.clients.media import UploadError
from buzztap.domain.drafting import NewDraft, PostCopy
from buzztap.domain.news import NewsStatus
from buzztap.maintenance.cleanup import CardCleanup
from buzztap.storage.drafts import SqliteDraftStore
from buzztap.storage.maintenance import SqliteMaintenanceStore
from tests.news_factory import add_story

COPY = PostCopy("x", "ig", (), "title", "sub", "alt")


class FakeAlerter:
    def __init__(self):
        self.keys: list[str] = []

    async def alert(self, key, text, *, silent=False):
        self.keys.append(key)
        return True


class FakeRemote:
    def __init__(self, error=False):
        self.error, self.deleted = error, []

    async def delete(self, url):
        if self.error:
            raise UploadError("no")
        self.deleted.append(url)


def draft(database, clock, path="", url="", title="A story"):
    news_id = add_story(database, clock, title, status=NewsStatus.SHORTLISTED)
    new = NewDraft(news_id, COPY, str(path), url, "m")
    return news_id, SqliteDraftStore(database, clock).create(new).id


def test_cleanup_deletes_only_old_cards_it_made(database, clock, tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    old, outside = cards / "old.jpg", tmp_path / "keep.jpg"
    old.write_bytes(b"x")
    outside.write_bytes(b"x")
    _, first = draft(database, clock, old, "https://m/old.jpg", "One")
    draft(database, clock, outside, "", "Two")
    clock.advance(days=31)
    recent = cards / "new.jpg"
    recent.write_bytes(b"x")
    draft(database, clock, recent, "https://m/new.jpg", "Three")
    remote = FakeRemote()
    store = SqliteMaintenanceStore(database)
    cleanup = CardCleanup(store, cards, remote, FakeAlerter(), clock)
    assert asyncio.run(cleanup.run()) == 2
    assert not old.exists() and outside.exists() and recent.exists()
    assert remote.deleted == ["https://m/old.jpg"]
    saved = SqliteDraftStore(database).get(first)
    assert (saved.card_path, saved.card_url) == ("", "")
    assert asyncio.run(cleanup.run()) == 0


@pytest.mark.parametrize("remote", [FakeRemote(error=True), None])
def test_cleanup_keeps_the_url_it_could_not_delete(database, clock, tmp_path, remote):
    _, draft_id = draft(database, clock, "", "https://m/old.jpg")
    clock.advance(days=31)
    alerts = FakeAlerter()
    cleanup = CardCleanup(SqliteMaintenanceStore(database), tmp_path, remote, alerts, clock)
    assert asyncio.run(cleanup.run()) == 0
    assert SqliteDraftStore(database).get(draft_id).card_url == "https://m/old.jpg"
    assert bool(alerts.keys) is (remote is not None)
