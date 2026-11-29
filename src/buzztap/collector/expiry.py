"""Expire stories nobody acted on."""

import logging
from datetime import timedelta

from buzztap.collector.ports import NewsStore
from buzztap.common.clock import Clock, utc_now

log = logging.getLogger(__name__)


class ExpiryJob:
    """Marks unfinished items `EXPIRED` once they are too old."""

    def __init__(self, store: NewsStore, max_age: timedelta, clock: Clock = utc_now) -> None:
        """`max_age` counts from when the item was first seen."""
        self._store = store
        self._max_age = max_age
        self._clock = clock

    async def run(self) -> int:
        """Expire old items and return how many."""
        now = self._clock()
        expired = self._store.expire(now - self._max_age, now)
        log.info("expiry finished", extra={"expired": expired})
        return expired
