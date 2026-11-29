"""The "alive" heartbeat."""

import logging
import sqlite3
import time
from pathlib import Path

from buzztap.common.clock import Clock, to_iso, utc_now
from buzztap.ops.ports import HealthProbe, HeartbeatPusher

log = logging.getLogger(__name__)

_MS_PER_SECOND = 1000


class Heartbeat:
    """Runs on the main event loop, so a blocked loop shows up as a missed beat."""

    def __init__(
        self,
        probe: HealthProbe,
        pusher: HeartbeatPusher,
        push_url: str,
        alive_file: Path,
        clock: Clock = utc_now,
    ) -> None:
        """`alive_file` is what the container healthcheck reads."""
        self._probe = probe
        self._pusher = pusher
        self._push_url = push_url
        self._alive_file = alive_file
        self._clock = clock

    async def beat(self) -> bool:
        """Check health, touch the alive file and tell the monitor.

        Returns:
            True if the self-check passed (even if the push failed).

        Side effects:
            Writes the alive file when healthy; pushes `down` with a reason when not.
        """
        started = time.perf_counter()
        try:
            self._probe.ping()
            self._alive_file.parent.mkdir(parents=True, exist_ok=True)
            self._alive_file.write_text(to_iso(self._clock()), encoding="utf-8")
        except (sqlite3.Error, OSError) as exc:
            log.error("alive check failed", exc_info=True)
            reason = f"self-check failed: {type(exc).__name__}"
            await self._pusher.push(self._push_url, status="down", msg=reason)
            return False
        elapsed_ms = int((time.perf_counter() - started) * _MS_PER_SECOND)
        pushed = await self._pusher.push(self._push_url, ping_ms=elapsed_ms)
        log.info("alive", extra={"kuma_pushed": pushed})
        return True
