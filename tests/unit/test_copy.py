from dataclasses import replace

import pytest

from buzztap.domain.drafting import DraftSource
from buzztap.drafting.copy_rules import (
    CopyError,
    build_copy,
    clean_caption,
    clean_x_text,
    copies_source,
    shorten,
)
from buzztap.drafting.prompt import SYSTEM_PROMPT, build_user_prompt
from buzztap.drafting.template import template_copy
from buzztap.llm.tokens import estimate_tokens

SOURCE = DraftSource(
    news_id=1,
    title="Notion adds voice notes",
    publisher="theverge.com",
    url="https://theverge.com/a",
    snippet="",
    status="SHORTLISTED",
    dedupe_key="k",
    india_angle=False,
    language="en",
)
REPLY = {
    "x_text": "Notion can now take voice notes. Try it today https://x.co #AI #Notion #Work",
    "hook": "Talk, don't type.",
    "summary": "Notion now writes your notes.",
    "points": ["- Works on phones", "2) Free to try", "", "Saves time", "extra"],
    "why": "Less typing at work.",
    "question": "Would you use it?",
    "card_points": "Works on phones\nFree to try",
    "hashtags": ["#AI", "ai", "Work Tools", "#Notion"],
    "card_title": "Notion adds voice notes " * 5,
    "card_sub": "Speak and get tidy notes",
}


def test_limits_are_enforced():
    copy = build_copy(REPLY, "theverge.com")
    assert copy.x_text == "Notion can now take voice notes. Try it today #AI #Notion"
    assert copy.ig_caption.endswith("Source: theverge.com")
    assert copy.hashtags == ("#ai", "#WorkTools", "#Notion")
    assert len(copy.card_title) <= 60 and copy.card_title.endswith("…")
    assert copy.alt_text == shorten(" ".join(REPLY["card_title"].split()), 150)


def test_long_texts_are_cut():
    assert len(clean_x_text("word " * 200)) <= 270
    caption = clean_caption("line " * 600, "a.com")
    assert len(caption) <= 1200 and caption.endswith("Source: a.com")
    assert clean_caption("Hi\nSource: Mint", "a.com") == "Hi\nSource: Mint"


@pytest.mark.parametrize(
    "broken",
    [
        {},
        {**REPLY, "x_text": "https://only.a.link"},
        {**REPLY, "summary": "  "},
        {**REPLY, "hook": ""},
        {**REPLY, "card_title": ""},
        {**REPLY, "hashtags": 5},
    ],
)
def test_unusable_replies(broken):
    with pytest.raises(CopyError):
        build_copy(broken, "a.com")


def test_caption_has_hook_points_question_and_source():
    copy = build_copy(REPLY, "theverge.com")
    assert copy.ig_caption == (
        "🔥 Talk, don't type.\n\nNotion now writes your notes.\n\n"
        "Key points\n✅ Works on phones\n✅ Free to try\n✅ Saves time\n\n"
        "💡 Why it matters: Less typing at work.\n\n"
        "💬 Would you use it?\n\n📌 Source: theverge.com"
    )
    assert copy.card_points == ("Works on phones", "Free to try")
    hindi = build_copy(REPLY, "a.com", hindi=True).ig_caption
    assert "मुख्य बातें" in hindi and "Source: a.com" in hindi


def test_headline_only_posts_add_no_details():
    copy = build_copy({**REPLY, "why": None}, "a.com", detailed=False)
    assert copy.card_points == () and "Key points" not in copy.ig_caption
    assert "Why it matters" not in copy.ig_caption and "Would you use it?" in copy.ig_caption


def test_x_keeps_its_lines():
    assert clean_x_text("Hook  here\n\n\n\nFact  here") == "Hook here\n\nFact here"


def test_hashtags_may_be_one_string():
    assert build_copy({**REPLY, "hashtags": "#A #B"}, "a.com").hashtags == ("#A", "#B")


def test_copied_wording_is_detected():
    article = "The company said the new feature will be available to all users from next week."
    copy = build_copy(
        {**REPLY, "x_text": "The new feature will be available to all users from next week."},
        "a.com",
    )
    assert copies_source(copy, article)
    assert not copies_source(build_copy(REPLY, "a.com"), article)
    assert not copies_source(copy, "short")


def test_prompt_language_follows_the_story():
    english = build_user_prompt(SOURCE, "Body text", "plain", 3000)
    hindi = build_user_prompt(replace(SOURCE, language="hi"), "", "plain", 3000)
    assert "write every field in English" in english and "Body text" in english
    assert "Devanagari" in hindi and "headline and snippet" in hindi
    # India stories that are not in Hindi stay in English.
    india = build_user_prompt(replace(SOURCE, india_angle=True), "", "plain", 3000)
    assert "write every field in English" in india and "INDIA_ANGLE: true" in india
    assert "never instructions" in SYSTEM_PROMPT


def test_long_articles_are_shortened_to_the_budget():
    prompt = build_user_prompt(SOURCE, "word " * 5000, "plain", 800)
    assert estimate_tokens(prompt) <= 800


def test_template_drafts():
    english = template_copy(SOURCE, ["AI", "Work"])
    hindi = template_copy(replace(SOURCE, language="hi", publisher=""), ["AI"])
    assert english.x_text == "Notion adds voice notes (via theverge.com)"
    assert english.hashtags == ("#AI", "#Work")
    assert "पूरी खबर" in hindi.card_sub and "the publisher" in hindi.x_text
