"""Helpers that put stories into a test database."""

from buzztap.domain.news import NewsRecord, NewsStatus
from buzztap.storage.database import Database
from buzztap.storage.news import SqliteNewsStore
from tests.factories import FakeClock


def add_story(database: Database, clock: FakeClock, title: str, **overrides: object) -> int:
    """Insert a `NEW` story and return its id."""
    values: dict[str, object] = {
        "dedupe_key": title.lower(),
        "title": title,
        "status": NewsStatus.NEW,
        "first_seen_at": clock(),
        "query": "q",
        "query_id": "q01",
        "edition": "global",
        "geo": "US",
        "source_feed": "https://example.com/feed",
        "source_domain": "example.com",
        "source_tier": "tier2",
        "india_angle": False,
        "language": "en",
        "news_items": ({"title": title, "url": "https://example.com/a?x=1&y=2"},),
        "rule_score": 70,
        "momentum": 40,
        "novelty": 100,
        "credibility": 75,
        "monetisation": 50,
        **overrides,
    }
    news_id = SqliteNewsStore(database).add(NewsRecord(**values))
    assert news_id is not None
    return news_id


def status_of(database: Database, news_id: int) -> str:
    row = database.conn.execute("SELECT status FROM news WHERE id = ?", (news_id,)).fetchone()
    return str(row[0])
