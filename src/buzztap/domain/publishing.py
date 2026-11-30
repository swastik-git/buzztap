"""Posts and publishing results."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Platform(StrEnum):
    """Where a draft goes."""

    INSTAGRAM = "IG"
    X = "X"


class PostStatus(StrEnum):
    """Life cycle of a post (build plan Section 5)."""

    PUBLISHING = "PUBLISHING"
    POSTED = "POSTED"
    FAILED = "FAILED"
    SHARED_LINK = "SHARED_LINK"


@dataclass(frozen=True)
class PendingPost:
    """An Instagram post whose publication has not been confirmed."""

    post_id: int
    draft_id: int
    container_id: str


@dataclass(frozen=True)
class Published:
    """A confirmed publication."""

    post_id: int
    draft_id: int
    external_id: str
    permalink: str
    cooldown_until: datetime
