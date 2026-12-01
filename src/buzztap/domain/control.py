"""Owner controls and statistics shown by the bot."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Controls:
    """What the owner switched with `/pause` and `/quiet`."""

    paused: bool = False
    respect_quiet_hours: bool = True


@dataclass(frozen=True)
class PeriodStats:
    """Counts over a number of days."""

    collected: int = 0
    evaluated: int = 0
    shortlisted: int = 0
    rejected: int = 0
    digests: int = 0
    liked: int = 0
    disliked: int = 0

    @property
    def liked_pct(self) -> int | None:
        """Share of votes that were thumbs up, or None before the first vote."""
        votes = self.liked + self.disliked
        return round(self.liked * 100 / votes) if votes else None


@dataclass(frozen=True)
class Visitor:
    """Someone other than the owner who messaged the News bot."""

    user_id: int
    name: str
    username: str = ""
