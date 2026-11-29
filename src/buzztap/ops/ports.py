"""Interfaces the Ops logic depends on."""

from datetime import datetime, timedelta
from typing import Protocol


class MessageSender(Protocol):
    """Sends a text message to a chat."""

    async def send_message(self, chat_id: str, text: str, *, silent: bool = False) -> bool:
        """Return True if delivered; never raise."""
        ...


class HeartbeatPusher(Protocol):
    """Reports liveness to a monitor."""

    async def push(
        self, push_url: str, *, status: str = "up", msg: str = "OK", ping_ms: int | None = None
    ) -> bool:
        """Return True if accepted; never raise."""
        ...


class AlertStore(Protocol):
    """Remembers when each alert was sent."""

    def claim(self, key: str, now: datetime, interval: timedelta) -> tuple[bool, str | None]:
        """Reserve a send; return (claimed, previous timestamp)."""
        ...

    def release(self, key: str, previous: str | None) -> None:
        """Undo a claim."""
        ...


class HealthProbe(Protocol):
    """Something whose health can be checked."""

    def ping(self) -> None:
        """Raise if unhealthy."""
        ...


class Alerter(Protocol):
    """Raises an alert to the owner."""

    async def alert(self, key: str, text: str, *, silent: bool = False) -> bool:
        """Return True if the alert was sent now."""
        ...
