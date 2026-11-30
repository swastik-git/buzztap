"""Stories being drafted and the drafts made from them."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class DraftStatus(StrEnum):
    """Life cycle of a draft."""

    READY = "READY"
    PUBLISHING = "PUBLISHING"
    POSTED = "POSTED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class EditField(StrEnum):
    """Texts the owner can replace."""

    INSTAGRAM = "ig"
    X = "x"


HINDI = "hi"


@dataclass(frozen=True)
class DraftSource:
    """The story a draft is written from."""

    news_id: int
    title: str
    publisher: str
    url: str
    snippet: str
    status: str
    dedupe_key: str
    india_angle: bool
    published_at: datetime | None = None
    language: str = ""

    @property
    def in_hindi(self) -> bool:
        """True when the story itself is in Hindi; every other story gets an English post."""
        return self.language == HINDI


@dataclass(frozen=True)
class Article:
    """The text of a story and the page it came from; empty when it cannot be read."""

    text: str = ""
    url: str = ""


@dataclass(frozen=True)
class PostCopy:
    """The words of a post."""

    x_text: str
    ig_caption: str
    hashtags: tuple[str, ...]
    card_title: str
    card_sub: str
    alt_text: str
    card_points: tuple[str, ...] = ()


@dataclass(frozen=True)
class NewDraft:
    """A draft about to be stored."""

    news_id: int
    copy: PostCopy
    card_path: str
    card_url: str
    model_used: str
    warnings: tuple[str, ...] = ()
    source_url: str = ""


@dataclass(frozen=True)
class Draft:
    """A stored draft."""

    id: int
    news_id: int
    copy: PostCopy
    card_path: str
    card_url: str
    model_used: str
    status: DraftStatus
    warnings: tuple[str, ...] = ()
    source_url: str = ""
