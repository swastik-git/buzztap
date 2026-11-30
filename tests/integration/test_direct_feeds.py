"""Publisher feeds keep only recent, dated posts."""

import asyncio
from datetime import timedelta
from email.utils import format_datetime

from buzztap.collector.results import FetchResult, FetchStatus
from tests.integration.test_collector import EMPTY, build, rows

__all__ = ["build"]  # the fixture


def feed(clock) -> FetchResult:
    def item(title, age_hours):
        date = ""
        if age_hours is not None:
            moment = clock() - timedelta(hours=age_hours)
            date = f"<pubDate>{format_datetime(moment)}</pubDate>"
        link = f"https://blog.n8n.io/{title.split()[-1]}/"
        return f"<item><title>{title}</title><link>{link}</link>{date}</item>"

    items = [
        item("ChatGPT automation arrives in n8n today", 2),
        item("ChatGPT automation shipped long ago", 24 * 30),
        item("ChatGPT automation without a date", None),
    ]
    body = f'<rss version="2.0"><channel><title>n8n</title>{"".join(items)}</channel></rss>'
    return FetchResult(FetchStatus.OK, "200", body.encode())


def test_old_and_undated_posts_are_ignored(build, database, clock):
    answer = feed(clock)
    service, *_ = build(lambda url: answer if "blog.n8n.io" in url else EMPTY)
    asyncio.run(service.run())
    stored = rows(database)
    assert [row["title"] for row in stored] == ["ChatGPT automation arrives in n8n today"]
    assert stored[0]["source_domain"].endswith("n8n.io") and stored[0]["source_tier"] == "official"
