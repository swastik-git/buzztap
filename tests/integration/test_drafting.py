"""The drafter with real storage and cards, and fake article, model and uploader."""

import asyncio

import pytest

from buzztap.clients.media import UploadError
from buzztap.domain.drafting import Article, DraftStatus, EditField
from buzztap.domain.news import NewsStatus
from buzztap.drafting.card import Brand, CardRenderer
from buzztap.drafting.service import NOT_UPLOADED_WARNING, Drafter, DraftError, Studio
from buzztap.drafting.writer import (
    HEADLINE_ONLY_WARNING,
    NOT_HINDI_WARNING,
    TEMPLATE_MODEL,
    CopyWriter,
)
from buzztap.llm.errors import LLMUnavailableError
from buzztap.llm.models import LLMResult
from buzztap.storage.drafts import SqliteDraftStore
from tests.factories import ROOT
from tests.news_factory import add_story, status_of

REPLY = {
    "x_text": "Voice notes are here.",
    "hook": "Talk instead of typing.",
    "summary": "Voice notes are now built in.",
    "points": ["Works on phones"],
    "card_points": ["Works on phones"],
    "hashtags": ["AI"],
    "card_title": "Voice notes arrive",
    "card_sub": "Speak and get notes",
    "alt_text": "Card",
}


class FakeArticles:
    def __init__(self, text=""):
        self.text = text

    async def read(self, headline, url, domain):
        return Article(self.text, "https://example.com/story" if self.text else "")


class FakeModel:
    def __init__(self, reply=REPLY, error=None):
        self.reply, self.error, self.prompts = reply, error, []

    async def complete_json(self, task, system, user, *, max_tokens=0):
        self.prompts.append((task, user))
        if self.error:
            raise self.error
        return LLMResult(self.reply, "groq", "writer-model")


class FakeUploader:
    def __init__(self, error=None):
        self.error, self.uploads = error, []

    async def upload(self, local, relative):
        self.uploads.append(relative)
        if self.error:
            raise self.error
        return f"https://media.example/{relative}"


class FakeAlerter:
    def __init__(self):
        self.keys = []

    async def alert(self, key, text, *, silent=False):
        self.keys.append(key)
        return True


@pytest.fixture
def make(database, clock, tmp_path):
    def factory(model=None, article="Full article text", uploader=None):
        model = model or FakeModel()
        writer = CopyWriter(
            FakeArticles(article),
            model,
            "plain",
            lambda: ["AI"],
            max_call_tokens=6000,
            max_output_tokens=1800,
        )
        cards = CardRenderer(
            ROOT / "assets" / "fonts", tmp_path, Brand("#111111", "#FF5A1F", "#FFFFFF", "@b")
        )
        alerts = FakeAlerter()
        studio = Studio(SqliteDraftStore(database, clock), writer, cards, uploader, alerts)
        return Drafter(studio, clock), model, alerts

    return factory


def story(database, clock, **overrides):
    return add_story(
        database, clock, "Notion adds voice notes", status=NewsStatus.SHORTLISTED, **overrides
    )


def test_creates_a_ready_draft_with_a_card(make, database, clock):
    news_id = story(database, clock)
    drafter, model, _ = make()
    draft = asyncio.run(drafter.create(news_id))
    assert draft.status is DraftStatus.READY and draft.model_used == "writer-model"
    assert draft.card_path.endswith(".jpg") and draft.card_url == "" and draft.warnings == ()
    assert status_of(database, news_id) == "DRAFTED"
    assert model.prompts[0][0] == "draft"
    assert draft.source_url == "https://example.com/story"
    assert draft.copy.card_points == ("Works on phones",)
    assert "✅ Works on phones" in draft.copy.ig_caption


def test_upload_outside_dry_run(make, database, clock):
    uploader = FakeUploader()
    drafter, _, _ = make(uploader=uploader)
    draft = asyncio.run(drafter.create(story(database, clock)))
    assert draft.card_url == f"https://media.example/{uploader.uploads[0]}"


def test_failed_upload_warns_and_alerts(make, database, clock):
    drafter, _, alerts = make(uploader=FakeUploader(UploadError("no")))
    draft = asyncio.run(drafter.create(story(database, clock)))
    assert NOT_UPLOADED_WARNING in draft.warnings and alerts.keys == ["upload_failed"]


def test_headline_only_and_template(make, database, clock):
    drafter, _, _ = make(article="")
    draft = asyncio.run(drafter.create(story(database, clock)))
    assert HEADLINE_ONLY_WARNING in draft.warnings
    drafter, _, _ = make(FakeModel(error=LLMUnavailableError("down")))
    draft = asyncio.run(drafter.create(draft.news_id))
    assert draft.model_used == TEMPLATE_MODEL
    drafter, _, _ = make(FakeModel(reply={"x_text": ""}))
    assert asyncio.run(drafter.create(draft.news_id)).model_used == TEMPLATE_MODEL


def test_hindi_stories_are_drafted_in_hindi(make, database, clock):
    news_id = story(database, clock, language="hi")
    drafter, model, _ = make()
    draft = asyncio.run(drafter.create(news_id))
    assert "Devanagari" in model.prompts[0][1]
    assert NOT_HINDI_WARNING in draft.warnings
    hindi = {**REPLY, "x_text": "अब आवाज़ से नोट्स"}
    drafter, _, _ = make(FakeModel(hindi))
    assert NOT_HINDI_WARNING not in asyncio.run(drafter.create(news_id)).warnings


def test_regenerate_supersedes(make, database, clock):
    drafter, _, _ = make()
    first = asyncio.run(drafter.create(story(database, clock)))
    second = asyncio.run(drafter.regenerate(first.id))
    store = SqliteDraftStore(database)
    assert store.get(first.id).status is DraftStatus.SUPERSEDED
    assert second.id != first.id
    with pytest.raises(DraftError, match="no longer open"):
        asyncio.run(drafter.regenerate(first.id))


def test_edit_replaces_text_within_limits(make, database, clock):
    drafter, _, _ = make()
    draft = asyncio.run(drafter.create(story(database, clock)))
    assert drafter.edit(draft.id, EditField.X, "word " * 100).copy.x_text.endswith("…")
    edited = drafter.edit(draft.id, EditField.INSTAGRAM, "My own words")
    assert edited.copy.ig_caption == "My own words\n\nSource: example.com"
    with pytest.raises(DraftError, match="empty"):
        drafter.edit(draft.id, EditField.X, "  ")


def test_reject_closes_draft_and_story(make, database, clock):
    drafter, _, _ = make()
    news_id = story(database, clock)
    draft = asyncio.run(drafter.create(news_id))
    store = SqliteDraftStore(database)
    assert store.reject(draft.id, clock()) and not store.reject(draft.id, clock())
    assert status_of(database, news_id) == "REJECTED"
    with pytest.raises(DraftError, match="rejected"):
        asyncio.run(drafter.create(news_id))
    with pytest.raises(DraftError):
        drafter.edit(draft.id, EditField.X, "x")


def test_unknown_story_and_broken_fonts(make, database, clock, tmp_path):
    drafter, _, _ = make()
    with pytest.raises(DraftError, match="no longer stored"):
        asyncio.run(drafter.create(999))
    drafter._studio.cards._fonts._folder = tmp_path  # no fonts here
    drafter._studio.cards._fonts._cache.clear()
    with pytest.raises(DraftError, match="card"):
        asyncio.run(drafter.create(story(database, clock)))


def test_source_reads_links(database, clock):
    news_id = story(database, clock)
    source = SqliteDraftStore(database).source(news_id)
    assert source.url == "https://example.com/a?x=1&y=2" and source.language == "en"
    assert source.title == "Notion adds voice notes"
