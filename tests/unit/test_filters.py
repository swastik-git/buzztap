"""Every rule filter, driven by the real sources file, with sample titles."""

import pytest

from buzztap.scoring.engine import Outcome, RuleEngine
from buzztap.scoring.matching import PhraseMatcher
from buzztap.sources.loader import load_sources
from tests.factories import SOURCES_PATH


@pytest.fixture(scope="module")
def engine() -> RuleEngine:
    return RuleEngine(load_sources(SOURCES_PATH))


@pytest.mark.parametrize(
    "title",
    [
        "ChatGPT stock tips for beginners",
        "Gemini helps pick a multibagger",
        "New AI tool for bitcoin traders",
        "Bollywood actor tries ChatGPT",
        "AI chatbot linked to suicide",
        "ChatGPT coupon: discount code inside",
        "Cricket score predicted by Gemini",
        # A global search exclusion, re-checked in Python.
        "ChatGPT astrology readings launch",
    ],
)
def test_blocked_phrases(engine, title):
    assert engine.evaluate(title).outcome is Outcome.BLOCK


def test_block_phrases_in_the_snippet_count(engine):
    assert engine.evaluate("ChatGPT news", "shares surge after launch").outcome is Outcome.BLOCK


@pytest.mark.parametrize(
    "title",
    [
        "ChatGPT for adult education",
        "Is AI the death of email? A Gmail and ChatGPT view",
        "AI studies tool launches for students",
        "Factors that make Claude useful",
    ],
)
def test_look_alike_words_are_not_blocked(engine, title):
    assert engine.evaluate(title).outcome is Outcome.ACCEPT


def test_make_com_is_a_keyword_but_make_is_not(engine):
    assert engine.evaluate("Make.com adds AI steps.").outcome is Outcome.ACCEPT
    assert engine.evaluate("How to make a better sandwich").outcome is Outcome.DROP


@pytest.mark.parametrize(
    ("title", "reason"),
    [
        ("ChatGPT rival raises $40M in Series A funding", "funding_only"),
        ("Researchers publish a study on Claude", "academic_only"),
    ],
)
def test_drop_rules(engine, title, reason):
    verdict = engine.evaluate(title)
    assert (verdict.outcome, verdict.reason) == (Outcome.DROP, reason)


@pytest.mark.parametrize(
    "title",
    [
        "ChatGPT startup raises funding and launches a product",
        "Researchers release a free Claude tool",
    ],
)
def test_drop_rules_spare_launches(engine, title):
    assert engine.evaluate(title).outcome is Outcome.ACCEPT


def test_rumours_are_flagged(engine):
    verdict = engine.evaluate("Gemini reportedly getting a new feature")
    assert verdict.outcome is Outcome.ACCEPT and verdict.flags == ("unverified",)


def test_weak_keywords_alone_do_not_qualify(engine):
    verdict = engine.evaluate("Google announcement: new app update")
    assert (verdict.outcome, verdict.reason) == (Outcome.DROP, "no niche keyword")


@pytest.mark.parametrize(
    "title",
    ["10 travel tips for Goa", "A step by step guide to baking bread", "Tutorial: knitting"],
)
def test_how_to_words_need_ai_context(engine, title):
    assert engine.evaluate(title).outcome is Outcome.DROP


@pytest.mark.parametrize(
    "title", ["10 AI tips for Goa travel planners", "Outlook tips for busy teams"]
)
def test_how_to_words_count_with_ai_or_a_product(engine, title):
    assert engine.evaluate(title).outcome is Outcome.ACCEPT


def test_niche_score_uses_priority_and_boosts(engine):
    p1 = engine.evaluate("Ollama on a laptop").match
    p0 = engine.evaluate("ChatGPT on a laptop").match
    boosted = engine.evaluate("ChatGPT now available free: how to use it").match
    assert (p1.score, p0.score) == (40, 60)
    assert boosted.score == 100  # capped
    assert "chatgpt" in [k.keyword for k in boosted.keywords]


def test_p2_keywords_do_not_qualify(engine):
    assert engine.evaluate("Upwork AI changes").outcome is Outcome.DROP


@pytest.mark.parametrize(
    ("title", "from_india", "expected"),
    [
        ("ChatGPT price in India announced", False, True),
        ("Claude plans from ₹500", False, True),
        ("ChatGPT adds a feature", True, True),
        ("ChatGPT adds a feature", False, False),
    ],
)
def test_india_angle(engine, title, from_india, expected):
    assert engine.evaluate(title, from_india=from_india).india_angle is expected


def test_phrase_boundaries():
    matcher = PhraseMatcher(["rs", "make.com", "no-code", "₹", "series a"])
    assert matcher.find("Users love it") == []
    assert matcher.find("Try Make.com, a NO-CODE tool for ₹99 in Series   A") == [
        "make.com",
        "no-code",
        "₹",
        "series a",
    ]
