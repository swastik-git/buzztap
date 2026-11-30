"""Finding a story on the publisher's own site."""

import asyncio

import httpx
import pytest
import respx

from buzztap.clients.article import ArticleClient
from buzztap.clients.publisher_search import PublisherSearch, same_title

HEADLINE = "Notion adds voice notes for busy teams"
BASE = "https://pub.example"
# Distinct paragraphs: the extractor drops repeated ones.
BODY = "".join(
    f"<p>Step {n}: Notion added a voice feature that writes meeting notes for busy teams.</p>"
    for n in range(12)
)


def page(title):
    html = f"<html><head><title>{title}</title></head><body><article>{BODY}</article>"
    return httpx.Response(200, html=html + "</body></html>")


def xml(text):
    return httpx.Response(200, text=text, headers={"Content-Type": "application/xml"})


def feed(link, title=HEADLINE):
    item = f"<item><title>{title}</title><link>{link}</link></item>"
    return xml(f'<rss version="2.0"><channel>{item}</channel></rss>')


def search(url="https://news.google.com/x", domain="pub.example"):
    async def go():
        async with httpx.AsyncClient() as http:
            pages = ArticleClient(http, lambda host: ["93.184.216.34"])
            return await PublisherSearch(pages).read(HEADLINE, url, domain)

    return asyncio.run(go())


@pytest.fixture
def site():
    with respx.mock(assert_all_called=False) as router:
        yield router


def nothing_else(router):
    router.get(url__startswith="https://").respond(404)


def test_titles_must_clearly_match():
    assert same_title(HEADLINE, f"{HEADLINE} | The Publisher")
    assert not same_title(HEADLINE, "What is Notion?")
    assert not same_title(HEADLINE, "")


def test_a_readable_link_is_used_directly(site):
    site.get(f"{BASE}/a").mock(return_value=page(HEADLINE))
    assert search(f"{BASE}/a").url == f"{BASE}/a"


def test_found_in_the_feed_named_by_the_home_page(site):
    link = '<link rel="alternate" type="application/rss+xml" href="/news.rss">'
    site.get(f"{BASE}/").respond(200, html=f"<html><head>{link}</head></html>")
    site.get(f"{BASE}/news.rss").mock(return_value=feed(f"{BASE}/story"))
    site.get(f"{BASE}/story").mock(return_value=page(HEADLINE))
    nothing_else(site)
    article = search()
    assert article.url == f"{BASE}/story" and "voice feature" in article.text


def test_found_through_the_sitemap(site):
    slug = f"{BASE}/notion-adds-voice-notes-for-busy-teams"
    site.get(f"{BASE}/robots.txt").respond(200, text=f"Sitemap: {BASE}/index.xml")
    site.get(f"{BASE}/index.xml").mock(
        return_value=xml(f"<sitemapindex><loc>{BASE}/post.xml</loc></sitemapindex>")
    )
    site.get(f"{BASE}/post.xml").mock(
        return_value=xml(f"<urlset><loc>{slug}</loc><loc>{BASE}/about</loc></urlset>")
    )
    site.get(slug).mock(return_value=page(HEADLINE))
    nothing_else(site)
    assert search().url == slug


def test_a_different_article_is_refused(site):
    site.get(f"{BASE}/feed/").mock(return_value=feed(f"{BASE}/story"))
    site.get(f"{BASE}/story").mock(return_value=page("What is Notion?"))
    nothing_else(site)
    assert search().text == ""


def test_links_to_other_sites_are_ignored(site):
    site.get(f"{BASE}/feed/").mock(return_value=feed("https://elsewhere.example/story"))
    other = site.get("https://elsewhere.example/story").mock(return_value=page(HEADLINE))
    nothing_else(site)
    assert search().text == "" and not other.called


@pytest.mark.parametrize("domain", ["", "localhost", "a.com/path", "10.0.0.1"])
def test_odd_domains_are_not_searched(domain):
    with respx.mock(assert_all_called=False) as router:
        route = router.get(url__startswith="https://")
        assert search(domain=domain).text == "" and not route.called
