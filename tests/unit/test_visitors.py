import asyncio

from buzztap.domain.control import Visitor
from buzztap.storage.visitors import SqliteVisitorStore
from buzztap.telegram_bot.visitors import MAX_NAME_CHARS, VisitorWatch, clean_name, notice


class FakeSender:
    def __init__(self, ok=True):
        self.ok, self.sent = ok, []

    async def send_message(self, chat_id, text, *, silent=False):
        self.sent.append((chat_id, text))
        return self.ok


def test_each_person_is_reported_once_with_the_total(database, clock):
    sender = FakeSender()
    watch = VisitorWatch(SqliteVisitorStore(database, clock), sender, "42")
    for user_id in (7, 7, 8):
        asyncio.run(watch.seen(user_id, "Asha Rao", "asha"))
    assert [chat for chat, _ in sender.sent] == ["42", "42"]
    assert "Asha Rao (@asha)" in sender.sent[0][1]
    assert "Total so far: 1" in sender.sent[0][1] and "Total so far: 2" in sender.sent[1][1]


def test_a_failed_notice_is_sent_next_time(database, clock):
    store = SqliteVisitorStore(database, clock)
    failing = FakeSender(ok=False)
    asyncio.run(VisitorWatch(store, failing, "42").seen(7, "A", ""))
    working = FakeSender()
    asyncio.run(VisitorWatch(store, working, "42").seen(7, "A", ""))
    assert len(failing.sent) == 1 and len(working.sent) == 1 and store.total() == 1


def test_names_are_made_safe():
    assert clean_name("A\n\u202eB\x00  C") == "A B C"
    assert len(clean_name("x" * 500)) == MAX_NAME_CHARS
    assert "no name" in notice(Visitor(1, ""), 1) and "@" not in notice(Visitor(1, ""), 1)
