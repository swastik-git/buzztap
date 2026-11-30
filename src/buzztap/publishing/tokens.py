"""Keep the Instagram token alive (long-lived tokens last about 60 days)."""

import logging
from datetime import datetime, timedelta
from typing import Protocol

from buzztap.clients.instagram import InstagramError
from buzztap.common.clock import Clock, from_iso, to_iso, utc_now
from buzztap.ops.ports import Alerter
from buzztap.publishing.ports import Instagram

log = logging.getLogger(__name__)

# Names of rows in the key-value table, not secrets.
TOKEN_KEY = "ig_token"  # noqa: S105
EXPIRY_KEY = "ig_token_expires_at"
WARN_BEFORE = timedelta(days=7)


class KeyValues(Protocol):
    """The key-value table."""

    def kv_get(self, key: str) -> str | None:
        """Read."""
        ...

    def kv_set(self, key: str, value: str) -> None:
        """Write."""
        ...


def current_token(store: KeyValues, initial: str) -> str:
    """The refreshed token if one is stored, else the one from `.env`."""
    return store.kv_get(TOKEN_KEY) or initial


class TokenKeeper:
    """Refreshes weekly and warns before expiry."""

    def __init__(
        self,
        store: KeyValues,
        instagram: Instagram,
        alerts: Alerter,
        *,
        configured: bool,
        clock: Clock = utc_now,
    ) -> None:
        """With Instagram unconfigured, both jobs do nothing."""
        self._store = store
        self._instagram = instagram
        self._alerts = alerts
        self._configured = configured
        self._clock = clock

    async def refresh(self) -> bool:
        """Get a new token and store it with its expiry."""
        if not self._configured:
            return False
        try:
            token = await self._instagram.refresh_token()
        except InstagramError as exc:
            await self._alerts.alert("ig_token_refresh", f"Instagram token refresh failed: {exc}")
            await self.warn_if_expiring()
            return False
        expires = self._clock() + timedelta(seconds=token.expires_in)
        self._store.kv_set(TOKEN_KEY, token.access_token)
        self._store.kv_set(EXPIRY_KEY, to_iso(expires))
        log.info("instagram token refreshed", extra={"expires": to_iso(expires)})
        return True

    async def warn_if_expiring(self) -> bool:
        """Alert when seven days or fewer remain."""
        expiry = self._expiry()
        if not self._configured or expiry is None or expiry - self._clock() > WARN_BEFORE:
            return False
        days = max((expiry - self._clock()).days, 0)
        await self._alerts.alert(
            "ig_token_expiring", f"the Instagram token expires in {days} day(s)"
        )
        return True

    def _expiry(self) -> datetime | None:
        value = self._store.kv_get(EXPIRY_KEY)
        return from_iso(value) if value else None
