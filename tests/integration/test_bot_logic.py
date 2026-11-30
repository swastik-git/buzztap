"""Commands and buttons with real storage."""

import asyncio

import pytest

from buzztap.domain.news import FeedStats
from buzztap.sources.holder import SourcesHolder
from buzztap.storage.control import SqliteControlStore
from buzztap.storage.digests import SqliteDigestStore
from buzztap.storage.feed_stats import SqliteFeedStatsStore
from buzztap.telegram_bot.callbacks import UNKNOWN_BUTTON, Callbacks
from buzztap.telegram_bot.commands import CommandDeps, Commands
from tests.factories import SOURCES_PATH
from tests.news_factory import add_story, status_of


class FakeTop:
    def __init__(self, entries=()):
        self.entries = tuple(entries)

    def top(self, limit):
        return self.entries[:limit]


@pytest.fixture
def commands(database, clock):
    sources = SourcesHolder(SOURCES_PATH)
    sources.load()
    deps = CommandDeps(
        store=SqliteControlStore(database),
        feeds=SqliteFeedStatsStore(database),
        top=FakeTop(),
        sources=sources,
        local_time=lambda moment: moment,
        quiet_hours="23:30-07:30",
    )
    return Commands(deps, clock)


class FakeDrafts:
    def __init__(self):
        self.calls: list[tuple] = []

    async def draft(self, news_id):
        self.calls.append(("draft", news_id))

    async def regenerate(self, draft_id):
        self.calls.append(("regenerate", draft_id))

    async def reject(self, draft_id):
        self.calls.append(("reject", draft_id))

    async def ask_edit(self, draft_id, field):
        self.calls.append(("edit", draft_id, field.value))

    async def approve(self, draft_id):
        self.calls.append(("approve", draft_id))

    async def posted_on_x(self, draft_id):
        self.calls.append(("x", draft_id))


@pytest.fixture
def drafts():
    return FakeDrafts()


@pytest.fixture
def buttons(database, clock, drafts):
    return Callbacks(SqliteDigestStore(database), drafts, drafts, clock)


def shortlisted(database, clock, title):
    news_id = add_story(database, clock, title)
    database.conn.execute("UPDATE news SET status='SHORTLISTED' WHERE id=?", (news_id,))
    return news_id


def test_every_spec_command_exists(commands):
    wanted = {"top", "status", "stats", "feeds", "reload", "pause", "resume", "quiet", "help"}
    assert wanted <= set(commands.names)
    for name in wanted:
        assert commands.handle(name)
    assert "/top" in commands.handle("nonsense")


def test_pause_resume_and_quiet(commands, database):
    store = SqliteControlStore(database)
    commands.handle("pause")
    assert store.controls().paused
    assert "Digests: paused" in commands.handle("status")
    commands.handle("resume")
    assert not store.controls().paused
    commands.handle("quiet", ["off"])
    assert not store.controls().respect_quiet_hours
    assert "Quiet hours: off" in commands.handle("status")
    commands.handle("quiet", ["ON"])
    assert store.controls().respect_quiet_hours
    assert "/quiet on" in commands.handle("quiet")
    assert "/quiet on" in commands.handle("quiet", ["maybe"])


def test_status_and_stats(commands, database, clock):
    news_id = shortlisted(database, clock, "A story")
    store = SqliteDigestStore(database)
    digest = store.create([news_id])
    store.mark_sent(digest, clock())
    store.vote(news_id, 1, clock())
    SqliteControlStore(database).set_last_digest_at(clock())
    status = commands.handle("status")
    assert "Last digest: 01 Dec 12:00" in status and "SHORTLISTED 1" in status
    stats = commands.handle("stats")
    assert "Digests: 1 with 1 stories" in stats and "100% 👍" in stats


def test_stats_without_votes_and_empty_top(commands):
    assert "no votes yet" in commands.handle("stats")
    assert "No evaluated story" in commands.handle("top")
    assert "Last digest: never" in commands.handle("status")


def test_feeds_and_reload(commands, database):
    SqliteFeedStatsStore(database).add("2026-12-01", FeedStats("q01", fetched=3, last_http="200"))
    assert "<pre>" in commands.handle("feeds") and "q01" in commands.handle("feeds")
    assert commands.handle("reload").startswith("✅")


def test_votes_replace_each_other(buttons, database, clock):
    news_id = shortlisted(database, clock, "A story")
    assert buttons.handle(f"up:{news_id}").text == "Saved 👍"
    assert buttons.handle(f"dn:{news_id}").text == "Saved 👎"
    rows = database.conn.execute("SELECT news_id, vote FROM votes").fetchall()
    assert [tuple(r) for r in rows] == [(news_id, -1)]
    assert "no longer" in buttons.handle("up:999").text


def test_skip_all_rejects_the_digest(buttons, database, clock):
    first = shortlisted(database, clock, "One")
    second = shortlisted(database, clock, "Two")
    store = SqliteDigestStore(database)
    digest = store.create([first, second])
    assert buttons.handle(f"sk:{digest}").text == "Skipped 2 stories."
    assert status_of(database, first) == status_of(database, second) == "REJECTED"
    assert buttons.handle(f"sk:{digest}").text == "Nothing left to skip."


@pytest.mark.parametrize(
    ("data", "call"),
    [
        ("d:5", ("draft", 5)),
        ("rg:6", ("regenerate", 6)),
        ("rj:7", ("reject", 7)),
        ("ei:8", ("edit", 8, "ig")),
        ("ex:9", ("edit", 9, "x")),
        ("ap:3", ("approve", 3)),
        ("xp:4", ("x", 4)),
    ],
)
def test_draft_buttons_run_in_the_background(buttons, drafts, data, call):
    reaction = buttons.handle(data)
    assert reaction.text and drafts.calls == []
    asyncio.run(reaction.followup())
    assert drafts.calls == [call]


@pytest.mark.parametrize(
    "data", ["", "up:", "up:abc", "up:0", "up:1;DROP TABLE news", "zz:1", "up:" + "9" * 30]
)
def test_bad_callback_data_changes_nothing(buttons, database, data):
    assert buttons.handle(data).text == UNKNOWN_BUTTON
    assert database.conn.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 0
