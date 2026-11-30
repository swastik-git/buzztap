"""How a draft looks in Telegram."""

import html
from pathlib import Path
from typing import Protocol
from urllib.parse import urlencode

from buzztap.clients.telegram import MAX_CAPTION_CHARS
from buzztap.digest.formatting import Keyboard
from buzztap.domain.drafting import Draft

APPROVE = "ap"
POSTED_ON_X = "xp"
REGENERATE = "rg"
EDIT_IG = "ei"
EDIT_X = "ex"
REJECT = "rj"
X_INTENT_URL = "https://twitter.com/intent/tweet"
DRY_RUN_NOTE = "DRY_RUN is on: nothing will be uploaded or published."
DISABLED_NOTE = (
    "Instagram posting is disabled until the Instagram and Hostinger values are in .env. "
    "The X link works."
)


class PreviewSender(Protocol):
    """Sends the preview messages."""

    async def send_photo(self, chat_id: str, photo: Path, caption: str = "") -> bool:
        """Send the card."""
        ...

    async def send_html(self, chat_id: str, text: str, keyboard: Keyboard | None = None) -> bool:
        """Send text with buttons."""
        ...


def caption_of(draft: Draft) -> str:
    """The Instagram caption with its hashtags, as it would be posted."""
    tags = " ".join(draft.copy.hashtags)
    return f"{draft.copy.ig_caption}\n\n{tags}".strip()


def mode_note(*, dry_run: bool, enabled: bool) -> str:
    """Why Instagram posting is off, or an empty string when it is on."""
    if dry_run:
        return DRY_RUN_NOTE
    return "" if enabled else DISABLED_NOTE


def preview_text(draft: Draft, *, caption_shown: bool, note: str = "") -> str:
    """The message under the card: warnings, texts and notes."""
    copy = draft.copy
    parts = [f"<b>Draft #{draft.id}</b> · written by {html.escape(draft.model_used)}"]
    parts += [f"⚠️ {html.escape(warning)}" for warning in draft.warnings]
    if not caption_shown:
        parts.append(f"<b>Instagram</b>\n{html.escape(caption_of(draft))}")
    parts.append(f"<b>X</b> ({len(copy.x_text)} characters)\n{html.escape(copy.x_text)}")
    if note:
        parts.append(f"<i>{note}</i>")
    return "\n\n".join(parts)


def preview_keyboard(draft: Draft) -> Keyboard:
    """Publish, share, edit and reject buttons."""

    def button(text: str, action: str) -> dict[str, str]:
        return {"text": text, "callback_data": f"{action}:{draft.id}"}

    share = f"{X_INTENT_URL}?{urlencode({'text': draft.copy.x_text})}"
    return {
        "inline_keyboard": [
            [button("✅ Post to Instagram", APPROVE)],
            [
                {"text": "🐦 Open X share link", "url": share},
                button("✔ I posted on X", POSTED_ON_X),
            ],
            [
                button("🔁 Regenerate", REGENERATE),
                button("✏️ Edit IG", EDIT_IG),
                button("✏️ Edit X", EDIT_X),
            ],
            [button("❌ Reject", REJECT)],
        ]
    }


async def send_preview(
    sender: PreviewSender, chat_id: str, draft: Draft, *, note: str = ""
) -> bool:
    """Send the card, then the texts with buttons.

    Returns:
        True if the buttons arrived.
    """
    caption = caption_of(draft)
    fits = len(caption) <= MAX_CAPTION_CHARS
    shown = False
    if draft.card_path:
        photo_caption = caption if fits else draft.copy.card_title
        shown = await sender.send_photo(chat_id, Path(draft.card_path), photo_caption)
    return await sender.send_html(
        chat_id,
        preview_text(draft, caption_shown=shown and fits, note=note),
        preview_keyboard(draft),
    )
