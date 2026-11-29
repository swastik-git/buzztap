"""Rate-limited alerts to the owner."""

import logging
import sqlite3
from datetime import timedelta

from buzztap.common.clock import Clock, utc_now
from buzztap.common.redaction import Redactor
from buzztap.ops.ports import AlertStore, MessageSender

log = logging.getLogger(__name__)

ALERT_INTERVAL = timedelta(hours=1)
ALERT_PREFIX = "⚠️ BuzzTap: "


class AlertService:
    """Sends each alert key at most once per `ALERT_INTERVAL`."""

    def __init__(
        self,
        store: AlertStore,
        sender: MessageSender,
        chat_id: str,
        redact: Redactor,
        clock: Clock = utc_now,
    ) -> None:
        """`redact` matters: alert text may quote an exception containing a token."""
        self._store = store
        self._sender = sender
        self._chat_id = chat_id
        self._redact = redact
        self._clock = clock

    async def alert(self, key: str, text: str, *, silent: bool = False) -> bool:
        """Send an alert unless this key was sent recently.

        Args:
            key: Identity used for rate limiting.
            text: Human-readable problem.
            silent: Deliver without a sound.

        Returns:
            True if sent now. Never raises.

        Side effects:
            Logs the alert and records the send; a failed send is not recorded.
        """
        text = self._redact(text)
        log.warning("alert: %s", text, extra={"alert_key": key})
        message = f"{ALERT_PREFIX}{text}"
        try:
            claimed, previous = self._store.claim(key, self._clock(), ALERT_INTERVAL)
        except sqlite3.Error as exc:
            # A broken database is itself worth reporting, so send without rate limiting.
            log.error("alert rate limiter failed: %s", type(exc).__name__)
            return await self._sender.send_message(self._chat_id, message, silent=silent)
        if not claimed:
            return False
        sent = await self._sender.send_message(self._chat_id, message, silent=silent)
        if not sent:
            self._store.release(key, previous)
        return sent
