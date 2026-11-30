import asyncio

import pytest

from buzztap.domain.drafting import NewDraft, PostCopy
from buzztap.domain.news import NewsStatus
from buzztap.maintenance.health import DailyHealth, DiskCheck, HealthDeps, free_disk_pct
from buzztap.storage.digests import SqliteDigestStore
from buzztap.storage.drafts import SqliteDraftStore
from buzztap.storage.llm_usage import SqliteUsageStore
from buzztap.storage.maintenance import SqliteMaintenanceStore
from buzztap.storage.posts import SqlitePostStore
from tests.news_factory import add_story

COPY = PostCopy("x", "ig", (), "title", "sub", "alt")


class FakeAlerter:
    def __init__(self):
        self.keys: list[str] = []

    async def alert(self, key, text, *, silent=False):
        self.keys.append(key)
        return True


class FakeSender:
    def __init__(self):
        self.sent: list[tuple[str, bool]] = []

    async def send_message(self, chat_id, text, *, silent=False):
        self.sent.append((text, silent))
        return True


def draft(database, clock, path="", url="", title="A story"):
    news_id = add_story(database, clock, title, status=NewsStatus.SHORTLISTED)
    new = NewDraft(news_id, COPY, str(path), url, "m")
    return news_id, SqliteDraftStore(database, clock).create(new).id


def test_health_line_counts_the_last_day(database, clock):
    news_id, draft_id = draft(database, clock)
    digests = SqliteDigestStore(database)
    digests.mark_sent(digests.create([news_id]), clock())
    SqlitePostStore(database, clock).record_shared(draft_id, "2026-12-02T12:00:00Z")
    SqliteUsageStore(database).record("2026-12-01", "groq", "m", 1, 1)
    sender, checks = FakeSender(), []

    async def token_check():
        checks.append(True)

    deps = HealthDeps(
        SqliteMaintenanceStore(database), SqliteUsageStore(database), sender, "42", 10, token_check
    )
    line = asyncio.run(DailyHealth(deps, clock).run())
    assert "items 1 · digests 1 · drafts 1 · posts 1 · Groq 10%" in line
    assert sender.sent == [(line, True)] and checks == [True]


@pytest.mark.parametrize(("free", "alerted"), [(14, True), (15, False)])
def test_disk_check(tmp_path, free, alerted):
    alerts = FakeAlerter()
    assert asyncio.run(DiskCheck(tmp_path, alerts, lambda folder: free).run()) == free
    assert bool(alerts.keys) is alerted
    assert 0 <= free_disk_pct(tmp_path) <= 100
