"""The digest message (readable list) and its buttons."""

import html
from collections.abc import Sequence
from datetime import datetime

from buzztap.common.text import strip_html
from buzztap.domain.evaluation import DigestEntry

# Callback prefixes; Telegram allows at most 64 bytes of callback data.
DRAFT = "d"
LIKE = "up"
DISLIKE = "dn"
SKIP_ALL = "sk"

MAX_TITLE_CHARS = 140
# Telegram's limit on the text left after the HTML is parsed.
MAX_VISIBLE_CHARS = 4096
_DRAFTS_PER_ROW = 4
_VOTE_PAIRS_PER_ROW = 2
UNVERIFIED_ICON = "⚠️"
UPDATE_ICON = "🔁 Update"

Button = dict[str, str]
Keyboard = dict[str, list[list[Button]]]


def digest_message(entries: Sequence[DigestEntry], now: datetime) -> str:
    """The digest as Telegram HTML; `now` must be in local time."""
    header = f"🔥 BuzzTap · {now:%d %b, %H:%M} · {len(entries)} picks"
    return "\n\n".join([header, story_list(entries)])


def fit_to_message(entries: Sequence[DigestEntry], now: datetime) -> Sequence[DigestEntry]:
    """Drop the lowest-ranked stories until the digest fits in one message."""
    fitted = entries
    while len(fitted) > 1 and len(strip_html(digest_message(fitted, now))) > MAX_VISIBLE_CHARS:
        fitted = fitted[:-1]
    return fitted


def story_list(entries: Sequence[DigestEntry]) -> str:
    """Numbered stories with publisher, scores, platform and a link."""
    return "\n\n".join(_story(number, entry) for number, entry in enumerate(entries, 1))


def digest_keyboard(digest_id: int, entries: Sequence[DigestEntry]) -> Keyboard:
    """Draft buttons, thumbs per story and "Skip all"."""
    drafts = [_button(f"✍️ {n}", DRAFT, e.id) for n, e in enumerate(entries, 1)]
    votes = [
        [_button(f"👍 {n}", LIKE, e.id), _button(f"👎 {n}", DISLIKE, e.id)]
        for n, e in enumerate(entries, 1)
    ]
    rows = _chunks(drafts, _DRAFTS_PER_ROW)
    rows += [
        [button for pair in pairs for button in pair]
        for pairs in _chunks(votes, _VOTE_PAIRS_PER_ROW)
    ]
    rows.append([_button("🙈 Skip all", SKIP_ALL, digest_id)])
    return {"inline_keyboard": rows}


def _story(number: int, entry: DigestEntry) -> str:
    title = entry.title
    if len(title) > MAX_TITLE_CHARS:
        title = title[: MAX_TITLE_CHARS - 1].rstrip() + "…"
    marks = [UNVERIFIED_ICON] if entry.risk_flags else []
    if entry.is_update:
        marks.append(UPDATE_ICON)
    details = [
        html.escape(entry.publisher or "unknown source"),
        f"score {entry.final_score}",
        f"rule {entry.rule_score}",
        entry.platform,
    ]
    if entry.traffic_label:
        details.append(f"{html.escape(entry.traffic_label)} searches")
    if entry.risk_flags:
        details.append(html.escape(", ".join(entry.risk_flags)))
    if entry.url.startswith(("https://", "http://")):
        details.append(f'<a href="{html.escape(entry.url)}">Read ↗</a>')
    suffix = f" {' '.join(marks)}" if marks else ""
    return f"{number}. <b>{html.escape(title)}</b>{suffix}\n{' · '.join(details)}"


def _button(text: str, action: str, target: int) -> Button:
    return {"text": text, "callback_data": f"{action}:{target}"}


def _chunks[T](items: Sequence[T], size: int) -> list[list[T]]:
    return [list(items[i : i + size]) for i in range(0, len(items), size)]
