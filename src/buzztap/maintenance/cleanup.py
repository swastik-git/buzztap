"""Delete image cards older than the retention period, locally and on Hostinger."""

import logging
from datetime import timedelta
from pathlib import Path
from typing import Protocol

from buzztap.clients.media import UploadError
from buzztap.common.clock import Clock, utc_now
from buzztap.ops.ports import Alerter
from buzztap.storage.maintenance import OldCard, SqliteMaintenanceStore

log = logging.getLogger(__name__)

RETENTION = timedelta(days=30)


class RemoteMedia(Protocol):
    """Deletes uploaded cards."""

    async def delete(self, url: str) -> None:
        """Raise `UploadError` if the file could not be removed."""
        ...


class CardCleanup:
    """Only files that BuzzTap itself created are ever deleted."""

    def __init__(
        self,
        store: SqliteMaintenanceStore,
        cards_dir: Path,
        remote: RemoteMedia | None,
        alerts: Alerter,
        clock: Clock = utc_now,
    ) -> None:
        """`remote` is None in dry-run mode: nothing on Hostinger is touched."""
        self._store = store
        self._cards_dir = cards_dir.resolve()
        self._remote = remote
        self._alerts = alerts
        self._clock = clock

    async def run(self) -> int:
        """Remove old cards and return how many files were deleted."""
        deleted = 0
        failures = 0
        for card in self._store.old_cards(self._clock() - RETENTION):
            deleted += self._delete_local(card)
            if card.card_url and self._remote is not None:
                try:
                    await self._remote.delete(card.card_url)
                except UploadError as exc:
                    failures += 1
                    log.warning("remote card not deleted: %s", exc)
                    continue
                self._store.forget_card(card.draft_id, path=False, url=True)
                deleted += 1
        if failures:
            await self._alerts.alert("cleanup_failed", f"{failures} old card(s) not deleted")
        log.info("card cleanup finished", extra={"deleted": deleted})
        return deleted

    def _delete_local(self, card: OldCard) -> int:
        if not card.card_path:
            return 0
        path = Path(card.card_path).resolve()
        # A stored path outside the cards folder is never deleted.
        if not path.is_relative_to(self._cards_dir):
            log.warning("card path outside the cards folder left alone")
            return 0
        existed = path.is_file()
        path.unlink(missing_ok=True)
        self._store.forget_card(card.draft_id, path=True, url=False)
        return int(existed)
