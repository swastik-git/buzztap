"""Enforce the post limits on text from the model or the owner."""

import re
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from buzztap.common.text import collapse_spaces, normalise
from buzztap.domain.drafting import PostCopy

MAX_X_CHARS = 270
MAX_X_HASHTAGS = 2
MAX_CAPTION_CHARS = 1200
MAX_HASHTAGS = 10
MAX_CARD_TITLE_CHARS = 60
MAX_CARD_SUB_CHARS = 110
MAX_ALT_CHARS = 150
MAX_COPIED_WORDS = 8

_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"#\w+")


class CopyError(ValueError):
    """The model's reply cannot be turned into a post."""


class _RawCopy(BaseModel):
    model_config = ConfigDict(extra="ignore")

    x_text: str
    ig_caption: str
    card_title: str
    card_sub: str = ""
    alt_text: str = ""
    hashtags: list[str] = []

    @field_validator("hashtags", mode="before")
    @classmethod
    def _split(cls, value: object) -> object:
        return value.split() if isinstance(value, str) else value or []


def build_copy(data: dict[str, Any], publisher: str) -> PostCopy:
    """Validate and trim a reply.

    Args:
        data: Parsed JSON from the model.
        publisher: Named in the caption's source line.

    Returns:
        Copy within every limit.

    Raises:
        CopyError: A required text is missing or empty.
    """
    try:
        raw = _RawCopy.model_validate(data)
    except ValidationError as exc:
        raise CopyError(f"reply has {exc.error_count()} invalid field(s)") from exc
    copy = PostCopy(
        x_text=clean_x_text(raw.x_text),
        ig_caption=clean_caption(raw.ig_caption, publisher),
        hashtags=clean_hashtags(raw.hashtags),
        card_title=shorten(collapse_spaces(raw.card_title), MAX_CARD_TITLE_CHARS),
        card_sub=shorten(collapse_spaces(raw.card_sub), MAX_CARD_SUB_CHARS),
        alt_text=shorten(collapse_spaces(raw.alt_text or raw.card_title), MAX_ALT_CHARS),
    )
    if not copy.x_text or not copy.card_title or not raw.ig_caption.strip():
        raise CopyError("a required text is empty")
    return copy


def shorten(text: str, limit: int) -> str:
    """Cut at a word boundary and mark the cut, within `limit` characters."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip(" ,;:-") + "…"


def clean_x_text(text: str) -> str:
    """Remove links and extra hashtags and fit the length."""
    without_links = collapse_spaces(_URL_RE.sub("", text))
    for extra in _HASHTAG_RE.findall(without_links)[MAX_X_HASHTAGS:]:
        without_links = without_links.replace(extra, "", 1)
    return shorten(collapse_spaces(without_links), MAX_X_CHARS)


def clean_caption(text: str, publisher: str) -> str:
    """Keep line breaks, ensure a source line and fit the length."""
    lines = [collapse_spaces(line) for line in text.strip().splitlines()]
    body = "\n".join(lines).strip()
    source = f"Source: {publisher or 'the publisher'}"
    if "source:" in body.lower():
        return shorten(body, MAX_CAPTION_CHARS)
    return f"{shorten(body, MAX_CAPTION_CHARS - len(source) - 2)}\n\n{source}"


def clean_hashtags(tags: Sequence[str]) -> tuple[str, ...]:
    """Normalise to `#word`, without duplicates."""
    cleaned = (re.sub(r"[^\w]", "", tag) for tag in tags)
    unique = {f"#{tag}".lower(): f"#{tag}" for tag in cleaned if tag}
    return tuple(unique.values())[:MAX_HASHTAGS]


def copies_source(copy: PostCopy, source_text: str) -> bool:
    """True if a post repeats more than `MAX_COPIED_WORDS` consecutive source words."""
    words = normalise(source_text).split()
    size = MAX_COPIED_WORDS + 1
    grams = {" ".join(words[i : i + size]) for i in range(len(words) - size + 1)}
    if not grams:
        return False
    caption = "\n".join(
        line for line in copy.ig_caption.splitlines() if not line.lower().startswith("source:")
    )
    written = (f" {normalise(text)} " for text in (copy.x_text, caption))
    return any(f" {gram} " in text for text in written for gram in grams)
