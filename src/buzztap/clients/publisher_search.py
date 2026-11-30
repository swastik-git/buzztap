"""Find a story on its publisher's own site.

Google News gives only a headline and the publisher's domain. Publishers list their stories in
public feeds, site search feeds and sitemaps, so the article is looked up there. A page is
accepted only if its own title matches the headline: the wrong article would mean wrong facts.
"""

import asyncio
import logging
import re
from collections.abc import AsyncIterator
from urllib.parse import quote_plus, urljoin, urlsplit

import feedparser
from rapidfuzz import fuzz

from buzztap.clients.article import ArticleClient
from buzztap.common.text import normalise
from buzztap.domain.drafting import Article

log = logging.getLogger(__name__)

MIN_SHARED_PCT = 85
MIN_ORDER_PCT = 65
MIN_ARTICLE_WORDS = 80
SEARCH_TIMEOUT_SEC = 40.0
SEARCH_WORDS = 6
MAX_PAGE_TRIES = 3
MAX_SITEMAPS = 4
MIN_SLUG_WORDS = 3  # shorter addresses match too easily
_FEED_LINK = re.compile(r"<link[^>]+application/(?:rss|atom)\+xml[^>]*>", re.IGNORECASE)
_HREF = re.compile(r"""href=["']([^"']+)""", re.IGNORECASE)
_LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)", re.IGNORECASE)
_ROBOTS_SITEMAP = re.compile(r"^sitemap:\s*(\S+)", re.IGNORECASE | re.MULTILINE)
_DOMAIN = re.compile(r"^[a-z0-9.-]+\.[a-z]{2,}$", re.IGNORECASE)


def same_title(headline: str, found: str) -> bool:
    """True if two titles clearly describe the same article."""
    first, second = normalise(headline), normalise(found)
    if not first or not second:
        return False
    return (
        fuzz.token_set_ratio(first, second) >= MIN_SHARED_PCT
        and fuzz.token_sort_ratio(first, second) >= MIN_ORDER_PCT
    )


class PublisherSearch:
    """Implements the drafter's `ArticleReader` interface."""

    def __init__(self, pages: ArticleClient) -> None:
        """Every download goes through the safe article client."""
        self._pages = pages

    async def read(self, headline: str, url: str, domain: str) -> Article:
        """Return the story's text, from its link or from the publisher's site.

        Returns:
            The article, or an empty one if it cannot be found with certainty.
        """
        text = await self._pages.read(url)
        if text:
            return Article(text, url)
        if not _DOMAIN.match(domain):
            return Article()
        try:
            async with asyncio.timeout(SEARCH_TIMEOUT_SEC):
                return await self._search(headline, domain)
        except TimeoutError:
            log.info("publisher search timed out", extra={"domain": domain})
            return Article()

    async def _search(self, headline: str, domain: str) -> Article:
        base = f"https://{domain}/"
        tried: set[str] = set()
        async for link in self._candidates(headline, base):
            if link in tried or not _on_site(link, domain):
                continue
            tried.add(link)
            title, text = await self._pages.read_titled(link)
            if same_title(headline, title) and len(text.split()) >= MIN_ARTICLE_WORDS:
                log.info("article found on the publisher's site", extra={"domain": domain})
                return Article(text, link)
            if len(tried) >= MAX_PAGE_TRIES:
                break
        return Article()

    async def _candidates(self, headline: str, base: str) -> AsyncIterator[str]:
        """Likely links, cheapest source first."""
        words = " ".join(normalise(headline).split()[:SEARCH_WORDS])
        search = f"{base}?s={quote_plus(words)}&feed=rss2"
        for feed in [*await self._feed_urls(base), search]:
            for link in await self._feed_matches(headline, feed):
                yield link
        async for link in self._sitemap_matches(headline, base):
            yield link

    async def _feed_urls(self, base: str) -> list[str]:
        home = await self._pages.fetch_text(base)
        found = []
        for tag in _FEED_LINK.findall(home)[:2]:
            if (href := _HREF.search(tag)) and "comment" not in href.group(1):
                found.append(urljoin(base, href.group(1)))
        return list(dict.fromkeys([*found, urljoin(base, "feed/")]))

    async def _feed_matches(self, headline: str, feed_url: str) -> list[str]:
        body = await self._pages.fetch_text(feed_url)
        if not body:
            return []
        entries = (await asyncio.to_thread(feedparser.parse, body)).entries
        return [
            str(entry.get("link", ""))
            for entry in entries
            if same_title(headline, str(entry.get("title", "")))
        ]

    async def _sitemap_matches(self, headline: str, base: str) -> AsyncIterator[str]:
        """Links whose address reads like the headline, news and post sitemaps first."""
        robots = await self._pages.fetch_text(urljoin(base, "robots.txt"))
        queue = _ROBOTS_SITEMAP.findall(robots) or [urljoin(base, "sitemap.xml")]
        queue.sort(key=_sitemap_rank)
        for _ in range(MAX_SITEMAPS):
            if not queue:
                return
            body = await self._pages.fetch_text(queue.pop(0))
            links = _LOC.findall(body)
            if "<sitemapindex" in body:
                queue = sorted(links, key=_sitemap_rank)[:2] + queue
                continue
            for link in _best_links(headline, links):
                yield link


def _sitemap_rank(url: str) -> tuple[bool, bool]:
    lowered = url.lower()
    return ("news" not in lowered, "post" not in lowered)


def _best_links(headline: str, links: list[str]) -> list[str]:
    wanted = normalise(headline)

    def score(link: str) -> float:
        slug = normalise(link.rstrip("/").rsplit("/", 1)[-1].replace("-", " "))
        return fuzz.token_set_ratio(wanted, slug) if len(slug.split()) >= MIN_SLUG_WORDS else 0.0

    ranked = sorted(((score(link), link) for link in links), reverse=True)
    return [link for points, link in ranked[:MAX_PAGE_TRIES] if points >= MIN_SHARED_PCT]


def _on_site(link: str, domain: str) -> bool:
    host = (urlsplit(link).hostname or "").removeprefix("www.")
    wanted = domain.lower().removeprefix("www.")
    return host == wanted or host.endswith(f".{wanted}")
