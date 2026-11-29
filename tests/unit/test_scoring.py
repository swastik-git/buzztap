from datetime import UTC, datetime

import pytest

from buzztap.domain.news import NewsStatus, RecentItem
from buzztap.scoring.language import detect_language
from buzztap.scoring.niche import NicheMatch
from buzztap.scoring.parts import momentum_score, monetisation_score, novelty_score
from buzztap.scoring.publishers import domain_of, rate_source
from buzztap.scoring.similarity import TitleIndex
from buzztap.sources.loader import load_sources
from buzztap.sources.models import Keyword
from tests.factories import SOURCES_PATH


@pytest.fixture(scope="module")
def config():
    return load_sources(SOURCES_PATH).config


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("ChatGPT launches", "en"),
        ("नया फीचर लॉन्च", "hi"),
        ("புதிய அம்சம்", "ta"),
        ("പുതിയ ഫീച്ചർ", "ml"),
        ("123 !!!", "und"),
    ],
)
def test_language_by_script(text, language):
    assert detect_language(text) == language


@pytest.mark.parametrize(
    ("url", "tier", "score"),
    [
        ("https://www.reuters.com/x", "tier1", 100),
        ("https://news.microsoft.com/x", "official", 90),
        ("https://inc42.com/x", "tier2", 75),
        ("https://someblog.example/x", "unknown", 50),
        ("https://www.prnewswire.com/x", "press_wire", 30),
        ("https://notreuters.com/x", "unknown", 50),
        ("https://cdn.taboola.com/x", "unknown", 35),
        ("https://www.msn.com/en-in/money/x", "unknown", 35),
    ],
)
def test_source_rating(config, url, tier, score):
    rating = rate_source(domain_of(url), url, config)
    assert (rating.tier, rating.credibility) == (tier, score)


@pytest.mark.parametrize(
    ("sources", "queries", "traffic", "expected"),
    [(1, 1, None, 20), (3, 2, None, 70), (1, 1, 2500, 40), (1, 1, 500000, 80), (9, 9, 0, 100)],
)
def test_momentum(config, sources, queries, traffic, expected):
    rules = config.scoring_rules.momentum
    assert momentum_score(sources, queries, traffic, rules) == expected


def test_novelty():
    assert (novelty_score(False), novelty_score(True)) == (100, 0)


def keyword(priority, intent):
    return Keyword(category="C1", keyword="x", priority=priority, intent=intent)


@pytest.mark.parametrize(
    ("keywords", "text", "expected"),
    [
        ([keyword("P0", "product")], "", 100),
        ([keyword("P1", "product")], "", 50),
        ([keyword("P0", "news")], "now free", 50),
        ([keyword("P0", "news")], "freedom", 0),
    ],
)
def test_monetisation(config, keywords, text, expected):
    match = NicheMatch(tuple(keywords), 60)
    assert monetisation_score(match, text, config.scoring_rules.monetisation) == expected


def recent(news_id, title):
    when = datetime(2026, 12, 1, tzinfo=UTC)
    return RecentItem(news_id, title, NewsStatus.NEW, when, "a.com", "q01")


def test_similar_titles_are_found():
    index = TitleIndex([recent(1, "OpenAI launches ChatGPT voice for Excel")], threshold=85)
    index.add(recent(2, "Gardening in winter"))
    assert [i.id for i in index.similar("ChatGPT voice for Excel launches, OpenAI")] == [1]
    assert index.similar("n8n adds an MCP server") == []
    assert index.similar("!!!") == []
