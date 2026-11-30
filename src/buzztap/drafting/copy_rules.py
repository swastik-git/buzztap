"""Enforce the post limits on text from the model or the owner."""

import re
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from buzztap.common.text import collapse_spaces, normalise
from buzztap.domain.drafting import PostCopy
from buzztap.drafting.post_format import CaptionParts, compose_caption

MAX_X_CHARS = 270
MAX_X_HASHTAGS = 2
MAX_CAPTION_CHARS = 1200
MAX_HASHTAGS = 10
MAX_CARD_TITLE_CHARS = 60
MAX_CARD_SUB_CHARS = 200
MAX_POINTS = 3
MAX_CARD_POINT_CHARS = 64
MAX_HOOK_CHARS = 90
MAX_SUMMARY_CHARS = 420
MAX_POINT_CHARS = 100
MAX_WHY_CHARS = 220
MAX_QUESTION_CHARS = 110
MAX_ALT_CHARS = 150
MAX_COPIED_WORDS = 8

_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"#\w+")
_BLANKS_RE = re.compile(r"\n{3,}")
_BULLET_RE = re.compile(r"^\s*(?:[-*•✅]+|\d+[.)])\s*")


class CopyError(ValueError):
    """The model's reply cannot be turned into a post."""


class _RawCopy(BaseModel):
    model_config = ConfigDict(extra="ignore")

    x_text: str
    hook: str
    summary: str
    points: list[str] = []
    why: str = ""
    question: str = ""
    card_title: str
    card_sub: str = ""
    card_points: list[str] = []
    alt_text: str = ""
    hashtags: list[str] = []

    @field_validator("hashtags", mode="before")
    @classmethod
    def _split(cls, value: object) -> object:
        return value.split() if isinstance(value, str) else value or []

    @field_validator("points", "card_points", mode="before")
    @classmethod
    def _lines(cls, value: object) -> object:
        return value.splitlines() if isinstance(value, str) else value or []

    @field_validator("why", "question", mode="before")
    @classmethod
    def _optional(cls, value: object) -> object:
        return value or ""


def build_copy(
    data: dict[str, Any], publisher: str, *, hindi: bool = False, detailed: bool = True
) -> PostCopy:
    """Validate and trim a reply, and lay out the Instagram caption.

    Args:
        data: Parsed JSON from the model.
        publisher: Named in the caption's source line.
        hindi: Use Hindi section headings.
        detailed: False when only the headline was known: key points and "why it matters"
            are then dropped, so nothing can be made up.

    Returns:
        Copy within every limit.

    Raises:
        CopyError: A required text is missing or empty.
    """
    try:
        raw = _RawCopy.model_validate(data)
    except ValidationError as exc:
        raise CopyError(f"reply has {exc.error_count()} invalid field(s)") from exc
    parts = _caption_parts(raw, detailed=detailed)
    copy = PostCopy(
        x_text=clean_x_text(raw.x_text),
        ig_caption=clean_caption(compose_caption(parts, publisher, hindi=hindi), publisher),
        hashtags=clean_hashtags(raw.hashtags),
        card_title=_fit(raw.card_title, MAX_CARD_TITLE_CHARS),
        card_sub=_fit(raw.card_sub, MAX_CARD_SUB_CHARS),
        alt_text=_fit(raw.alt_text or raw.card_title, MAX_ALT_CHARS),
        card_points=_fit_all(raw.card_points, MAX_CARD_POINT_CHARS) if detailed else (),
    )
    if not all((copy.x_text, copy.card_title, parts.hook, parts.summary)):
        raise CopyError("a required text is empty")
    return copy


def _caption_parts(raw: _RawCopy, *, detailed: bool) -> CaptionParts:
    return CaptionParts(
        hook=_fit(raw.hook, MAX_HOOK_CHARS),
        summary=_fit(raw.summary, MAX_SUMMARY_CHARS),
        points=_fit_all(raw.points, MAX_POINT_CHARS) if detailed else (),
        why=_fit(raw.why, MAX_WHY_CHARS) if detailed else "",
        question=_fit(raw.question, MAX_QUESTION_CHARS),
    )


def _fit(text: str, limit: int) -> str:
    return shorten(collapse_spaces(text), limit)


def _fit_all(lines: Sequence[str], limit: int) -> tuple[str, ...]:
    """The first few non-empty lines, without list markers."""
    cleaned = (_fit(_BULLET_RE.sub("", line), limit) for line in lines)
    return tuple(line for line in cleaned if line)[:MAX_POINTS]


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
    """Remove links and extra hashtags, keep line breaks and fit the length."""
    without_links = _keep_lines(_URL_RE.sub("", text))
    for extra in _HASHTAG_RE.findall(without_links)[MAX_X_HASHTAGS:]:
        without_links = without_links.replace(extra, "", 1)
    return shorten(_keep_lines(without_links), MAX_X_CHARS)


def _keep_lines(text: str) -> str:
    """Tidy spaces on every line and allow at most one empty line between them."""
    lines = "\n".join(collapse_spaces(line) for line in text.strip().splitlines())
    return _BLANKS_RE.sub("\n\n", lines).strip()


def clean_caption(text: str, publisher: str) -> str:
    """Keep line breaks, ensure a source line and fit the length."""
    body = _keep_lines(text)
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
        line for line in copy.ig_caption.splitlines() if "source:" not in line.lower()
    )
    written = (f" {normalise(text)} " for text in (copy.x_text, caption))
    return any(f" {gram} " in text for text in written for gram in grams)
