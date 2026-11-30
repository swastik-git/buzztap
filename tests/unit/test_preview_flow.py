"""The Telegram preview and what each button does afterwards, with fakes."""

import asyncio
from dataclasses import replace

from buzztap.domain.drafting import Draft, DraftStatus, EditField, PostCopy
from buzztap.drafting.service import DraftError
from buzztap.telegram_bot.draft_flow import DraftFlow, FlowDeps
from buzztap.telegram_bot.preview import preview_keyboard, preview_text, send_preview

COPY = PostCopy("X <text> & more", "Caption", ("#AI",), "Title", "Sub", "Alt")
DRAFT = Draft(3, 1, COPY, "card.jpg", "", "model-a", DraftStatus.READY, ("Check <this>",))


class FakeSender:
    def __init__(self, photo_ok=True):
        self.photo_ok = photo_ok
        self.photos, self.html, self.messages, self.prompts = [], [], [], []

    async def send_photo(self, chat_id, photo, caption=""):
        self.photos.append(caption)
        return self.photo_ok

    async def send_html(self, chat_id, text, keyboard=None):
        self.html.append((text, keyboard))
        return True

    async def send_message(self, chat_id, text, *, silent=False):
        self.messages.append(text)
        return True

    async def send_prompt(self, chat_id, text):
        self.prompts.append(text)
        return 77


class FakeDrafter:
    def __init__(self, error=None):
        self.error, self.calls = error, []

    async def create(self, news_id):
        self.calls.append(("create", news_id))
        await asyncio.sleep(0)
        if self.error:
            raise self.error
        return DRAFT

    async def regenerate(self, draft_id):
        return await self.create(draft_id)

    def edit(self, draft_id, field, text):
        if self.error:
            raise self.error
        self.calls.append(("edit", draft_id, field, text))
        return DRAFT


class FakeNotes:
    def __init__(self, ok=True):
        self.ok, self.edits = ok, {}

    def reject(self, draft_id, now):
        return self.ok

    def remember_edit(self, message_id, value):
        self.edits[message_id] = value

    def pending_edit(self, message_id):
        return self.edits.get(message_id, "")


def flow(drafter=None, notes=None, sender=None):
    sender = sender or FakeSender()
    deps = FlowDeps(drafter or FakeDrafter(), notes or FakeNotes(), sender, "42", True)
    return DraftFlow(deps), sender


def test_preview_text_and_buttons():
    text = preview_text(DRAFT, caption_shown=False, dry_run=True)
    assert "Draft #3" in text and "⚠️ Check &lt;this&gt;" in text
    assert "X &lt;text&gt; &amp; more" in text and "(15 characters)" in text
    assert "DRY_RUN is on" in text and "Caption\n\n#AI" in text
    keys = preview_keyboard(DRAFT)["inline_keyboard"]
    data = [b.get("callback_data") for row in keys for b in row]
    assert data == ["ap:3", None, "xp:3", "rg:3", "ei:3", "ex:3", "rj:3"]
    assert keys[1][0]["url"] == "https://twitter.com/intent/tweet?text=X+%3Ctext%3E+%26+more"


def test_short_caption_goes_under_the_card():
    sender = FakeSender()
    asyncio.run(send_preview(sender, "42", DRAFT, dry_run=False))
    assert sender.photos == ["Caption\n\n#AI"]
    assert "Instagram" not in sender.html[0][0] and "DRY_RUN" not in sender.html[0][0]


def test_long_caption_and_failed_photo_move_into_the_text():
    long = replace(DRAFT, copy=replace(COPY, ig_caption="c" * 1100))
    sender = FakeSender()
    asyncio.run(send_preview(sender, "42", long, dry_run=False))
    assert sender.photos == ["Title"] and "<b>Instagram</b>" in sender.html[0][0]
    sender = FakeSender(photo_ok=False)
    asyncio.run(send_preview(sender, "42", DRAFT, dry_run=False))
    assert "<b>Instagram</b>" in sender.html[0][0]


def test_double_tap_drafts_once():
    drafter = FakeDrafter()
    draft_flow, sender = flow(drafter)

    async def twice():
        await asyncio.gather(draft_flow.draft(1), draft_flow.draft(1))
        await draft_flow.draft(1)  # allowed again once finished

    asyncio.run(twice())
    assert drafter.calls == [("create", 1), ("create", 1)] and len(sender.html) == 2


def test_errors_are_told_to_the_owner():
    draft_flow, sender = flow(FakeDrafter(DraftError("expired story")))
    asyncio.run(draft_flow.draft(1))
    draft_flow, other = flow(FakeDrafter(RuntimeError("boom")))
    asyncio.run(draft_flow.regenerate(1))
    assert sender.messages == ["expired story"] and "Drafting failed" in other.messages[0]


def test_reject():
    draft_flow, sender = flow()
    asyncio.run(draft_flow.reject(3))
    draft_flow, closed = flow(notes=FakeNotes(ok=False))
    asyncio.run(draft_flow.reject(3))
    assert sender.messages == ["❌ Rejected."] and "no longer open" in closed.messages[0]


def test_edit_through_a_reply():
    drafter, notes = FakeDrafter(), FakeNotes()
    draft_flow, sender = flow(drafter, notes)
    asyncio.run(draft_flow.ask_edit(3, EditField.X))
    assert "270" in sender.prompts[0] and notes.edits == {77: "3:x"}
    asyncio.run(draft_flow.apply_edit(77, "better words"))
    assert drafter.calls == [("edit", 3, EditField.X, "better words")] and len(sender.html) == 1
    asyncio.run(draft_flow.apply_edit(99, "unrelated reply"))
    assert len(drafter.calls) == 1


def test_edit_error_is_told():
    notes = FakeNotes()
    notes.remember_edit(5, "3:ig")
    draft_flow, sender = flow(FakeDrafter(DraftError("closed")), notes)
    asyncio.run(draft_flow.apply_edit(5, "x"))
    assert sender.messages == ["closed"]
