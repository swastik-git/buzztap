"""The digest with real storage and a fake sender."""

import asyncio
from datetime import timedelta

import pytest

from buzztap.digest.selection import SelectionRules
from buzztap.digest.service import DigestConfig, DigestOutcome, DigestService
from buzztap.storage.control import SqliteControlStore
from buzztap.storage.digests import SqliteDigestStore
from tests.news_factory import add_story, status_of

RULES = SelectionRules(60, 40, 30, 8, 85, 2)


class FakeSender:
    def __init__(self, ok=True):
        self.ok = ok
        self.sent: list[tuple[str, str, dict]] = []

    async def send_html(self, chat_id, text, keyboard=None):
        self.sent.append((chat_id, text, keyboard))
        return self.ok


@pytest.fixture
def make(database, clock):
    def factory(sender=None, quiet=False):
        sender = sender or FakeSender()
        config = DigestConfig("42", timedelta(hours=24), lambda m: m, lambda m: quiet)
        service = DigestService(
            SqliteDigestStore(database),
            SqliteControlStore(database),
            sender,
            lambda: RULES,
            config,
            clock=clock,
        )
        return service, sender

    return factory


def scored(database, clock, title, final=80, **overrides):
    news_id = add_story(database, clock, title, **overrides)
    database.conn.execute(
        "UPDATE news SET status='SCORED', final_score=?, usefulness=70, platform='X' WHERE id=?",
        (final, news_id),
    )
    return news_id


def test_sends_once_and_never_repeats(make, database, clock):
    first = scored(database, clock, "Excel gains agents", 90)
    second = scored(database, clock, "Notion ships voice", 70)
    low = scored(database, clock, "Zapier adds MCP", 40)
    service, sender = make()
    report = asyncio.run(service.run())
    assert (report.outcome, report.picks) == (DigestOutcome.SENT, 2)
    chat, text, keyboard = sender.sent[0]
    assert chat == "42" and text.index("Excel") < text.index("Notion")
    assert keyboard["inline_keyboard"][-1][0]["callback_data"] == "sk:1"
    assert [status_of(database, i) for i in (first, second, low)] == [
        "SHORTLISTED",
        "SHORTLISTED",
        "SCORED",
    ]
    assert SqliteControlStore(database).last_digest_at() == "2026-12-01T12:00:00Z"
    assert asyncio.run(service.run()).outcome is DigestOutcome.NOTHING_NEW
    assert len(sender.sent) == 1


def test_failed_send_changes_nothing(make, database, clock):
    news_id = scored(database, clock, "Excel gains agents")
    service, _ = make(FakeSender(ok=False))
    assert asyncio.run(service.run()).outcome is DigestOutcome.FAILED
    assert status_of(database, news_id) == "SCORED"
    assert database.conn.execute("SELECT COUNT(*) FROM digests").fetchone()[0] == 0
    assert database.conn.execute("SELECT COUNT(*) FROM digest_items").fetchone()[0] == 0


def test_quiet_hours_and_pause(make, database, clock):
    scored(database, clock, "Excel gains agents")
    service, sender = make(quiet=True)
    assert asyncio.run(service.run()).outcome is DigestOutcome.QUIET
    SqliteControlStore(database).set_respect_quiet_hours(False)
    SqliteControlStore(database).set_paused(True)
    assert asyncio.run(service.run()).outcome is DigestOutcome.PAUSED
    assert sender.sent == []
    assert asyncio.run(service.run(force=True)).outcome is DigestOutcome.SENT


def test_rejected_stories_do_not_come_back(make, database, clock):
    first = scored(database, clock, "Excel gains agents")
    service, _ = make()
    asyncio.run(service.run())
    assert SqliteDigestStore(database).reject_digest(1, clock()) == 1
    assert status_of(database, first) == "REJECTED"
    clock.advance(hours=2)
    again = scored(database, clock, "Excel gains AI agents today")
    report = asyncio.run(service.run())
    assert (report.outcome, report.duplicates) == (DigestOutcome.NOTHING_NEW, 1)
    assert status_of(database, again) == "SKIPPED_DUP"


def test_posted_headlines_block_repeats_and_cooldown_allows_updates(make, database, clock):
    posted = scored(database, clock, "Claude reads PDFs")
    database.conn.execute("UPDATE news SET status='POSTED' WHERE id=?", (posted,))
    database.conn.execute(
        "INSERT INTO posts(news_id, dedupe_key, headline, platform, status, posted_at, "
        "cooldown_until) VALUES (?, 'k', 'Claude reads PDFs', 'IG', 'POSTED', ?, ?)",
        (posted, "2026-12-01T11:00:00Z", "2026-12-02T11:00:00Z"),
    )
    repeat = scored(database, clock, "Claude reads PDFs now")
    service, sender = make()
    asyncio.run(service.run())
    assert status_of(database, repeat) == "SKIPPED_DUP" and sender.sent == []


def test_top_does_not_change_anything(make, database, clock):
    news_id = scored(database, clock, "Excel gains agents")
    service, sender = make()
    assert [e.id for e in service.top(5)] == [news_id]
    assert status_of(database, news_id) == "SCORED" and sender.sent == []
