from dataclasses import replace
from datetime import UTC, datetime

import pytest

from buzztap.digest.formatting import (
    MAX_VISIBLE_CHARS,
    digest_keyboard,
    digest_message,
    fit_to_message,
)
from buzztap.digest.selection import SelectionRules, select
from buzztap.domain.evaluation import DigestEntry

RULES = SelectionRules(
    min_final=60,
    min_usefulness=40,
    min_credibility=30,
    max_items=8,
    fuzzy_threshold=85,
    india_only_per_10=2,
)
TOPICS = [
    "Excel gains agents",
    "Notion ships voice",
    "Zapier adds MCP",
    "Claude reads PDFs",
    "Cursor reviews code",
    "Ollama runs locally",
    "Gemini writes email",
    "Canva edits video",
    "Replit builds apps",
    "Perplexity shops",
    "Grok searches news",
    "Mistral opens weights",
]
NOW = datetime(2026, 11, 30, 14, 15, tzinfo=UTC)


def entry(news_id: int, **overrides) -> DigestEntry:
    values = {
        "id": news_id,
        "title": TOPICS[news_id % len(TOPICS)],
        "publisher": "example.com",
        "url": "https://example.com/a?x=1&y=2",
        "edition": "global",
        "final_score": 80,
        "rule_score": 90,
        "usefulness": 70,
        "credibility": 75,
        "platform": "BOTH",
        **overrides,
    }
    return DigestEntry(**values)


def ids(selection):
    return [p.id for p in selection.picks]


def test_keeps_score_order_and_limit():
    selection = select([entry(n) for n in range(12)], RULES)
    assert ids(selection) == list(range(8))


@pytest.mark.parametrize(
    "overrides", [{"final_score": 59}, {"usefulness": 39}, {"credibility": 29}]
)
def test_gates_drop_stories(overrides):
    assert select([entry(1, **overrides)], RULES).picks == ()


@pytest.mark.parametrize(("limit", "cap"), [(8, 2), (10, 2), (5, 1), (20, 4)])
def test_india_cap_scales_with_the_digest(limit, cap):
    assert replace(RULES, max_items=limit).india_cap == cap


def test_india_only_items_are_capped_but_tagged_global_ones_are_not():
    stories = [
        entry(1, edition="india"),
        entry(2, edition="trends_in"),
        entry(3, edition="india"),
        entry(4),
    ]
    assert ids(select(stories, RULES)) == [1, 2, 4]


def test_similar_to_rejected_or_posted_is_a_duplicate():
    selection = select([entry(0), entry(1)], RULES, rejected=["Excel gains AI agents"])
    assert (ids(selection), selection.duplicates) == ([1], (0,))


def test_duplicates_are_marked_even_below_the_bar():
    selection = select([entry(0, final_score=1)], RULES, rejected=[TOPICS[0]])
    assert selection.duplicates == (0,)


def test_cooldown_hides_unless_major_update():
    cooling = [TOPICS[0], TOPICS[1]]
    selection = select([entry(0), entry(1, is_major_update=True)], RULES, cooling=cooling)
    assert ids(selection) == [1] and selection.picks[0].is_update
    assert selection.duplicates == ()


def test_two_similar_stories_do_not_share_a_digest():
    selection = select([entry(0), entry(12, title=TOPICS[0] + " today")], RULES)
    assert ids(selection) == [0] and selection.duplicates == ()


def test_message_escapes_and_links():
    shown = entry(
        1, title="A <b> & B", risk_flags=("unverified",), traffic_label="20K+", is_update=True
    )
    text = digest_message([shown], NOW)
    assert text.startswith("🔥 BuzzTap · 30 Nov, 14:15 · 1 picks")
    assert "<b>A &lt;b&gt; &amp; B</b> ⚠️ 🔁 Update" in text
    assert '<a href="https://example.com/a?x=1&amp;y=2">Read ↗</a>' in text
    assert "score 80 · rule 90 · BOTH · 20K+ searches · unverified" in text


def test_unsafe_links_are_not_rendered():
    assert "<a " not in digest_message([entry(1, url="javascript:alert(1)")], NOW)


def test_long_titles_are_cut():
    text = digest_message([entry(1, title="word " * 100)], NOW)
    assert "…</b>" in text


def test_digest_is_trimmed_to_one_telegram_message():
    many = [entry(n, publisher="p" * 400) for n in range(20)]
    fitted = fit_to_message(many, NOW)
    assert 1 <= len(fitted) < 20
    assert len(digest_message(fitted, NOW)) <= MAX_VISIBLE_CHARS + 2000


def test_keyboard_layout_and_callback_size():
    keyboard = digest_keyboard(999_999, [entry(n) for n in range(1, 8)])["inline_keyboard"]
    assert [len(r) for r in keyboard] == [4, 3, 4, 4, 4, 2, 1]
    assert keyboard[0][0] == {"text": "✍️ 1", "callback_data": "d:1"}
    assert keyboard[-1][0]["callback_data"] == "sk:999999"
    assert all(len(b["callback_data"].encode()) <= 64 for row in keyboard for b in row)
