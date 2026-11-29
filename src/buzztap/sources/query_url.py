"""Check that each Google News URL still matches its query text and edition."""

from urllib.parse import parse_qs, quote, urlparse

from buzztap.sources.models import Edition, RssQuery

NEWS_SEARCH_URL = "https://news.google.com/rss/search"
# Google News locale parameters per edition: (hl, gl, ceid)
EDITION_LOCALE: dict[Edition, tuple[str, str, str]] = {
    "global": ("en-US", "US", "US:en"),
    "india": ("en-IN", "IN", "IN:en"),
}
_LOCALE_KEYS = ("hl", "gl", "ceid")


def expected_query_url(query: RssQuery, exclusions: str) -> str:
    """Build the URL a query should have."""
    hl, gl, ceid = EDITION_LOCALE[query.edition]
    encoded = quote(f"{query.query} {exclusions}", safe="-.")
    return f"{NEWS_SEARCH_URL}?q={encoded}&hl={hl}&gl={gl}&ceid={ceid}"


def check_query_url(query: RssQuery, exclusions: str) -> str | None:
    """Compare a query's URL with its text and edition.

    Args:
        query: The query to check.
        exclusions: `global_query_exclusions`, appended to every search.

    Returns:
        None if the URL matches, else the problem plus the URL to paste instead.
    """
    problem = _find_problem(query, exclusions)
    if problem is None:
        return None
    return f"{problem}. Use: {expected_query_url(query, exclusions)}"


def _find_problem(query: RssQuery, exclusions: str) -> str | None:
    parsed = urlparse(query.url)
    if f"{parsed.scheme}://{parsed.netloc}{parsed.path}" != NEWS_SEARCH_URL:
        return f"must start with {NEWS_SEARCH_URL}"
    params = parse_qs(parsed.query)
    if params.get("q") != [f"{query.query} {exclusions}"]:
        return "q= does not equal query + global_query_exclusions"
    wanted = dict(zip(_LOCALE_KEYS, EDITION_LOCALE[query.edition], strict=True))
    if any(params.get(key) != [value] for key, value in wanted.items()):
        return f"locale does not match edition {query.edition!r} ({wanted})"
    return None
