"""Dated database backups, keeping the newest few."""

import logging
from pathlib import Path

from buzztap.common.clock import Clock, utc_now
from buzztap.storage.maintenance import SqliteMaintenanceStore

log = logging.getLogger(__name__)

KEEP_BACKUPS = 7
_PATTERN = "buzztap-*.db"


class Backup:
    """Writes a consistent copy that the server's backup script can pick up."""

    def __init__(self, store: SqliteMaintenanceStore, folder: Path, clock: Clock = utc_now) -> None:
        """Backups are written into `folder`."""
        self._store = store
        self._folder = folder
        self._clock = clock

    def run(self) -> Path:
        """Write today's backup, remove old ones and return the new file."""
        target = self._folder / f"buzztap-{self._clock():%Y%m%d}.db"
        partial = target.with_suffix(".partial")
        partial.unlink(missing_ok=True)
        self._store.backup(partial)
        partial.replace(target)
        for old in sorted(self._folder.glob(_PATTERN))[:-KEEP_BACKUPS]:
            old.unlink()
        log.info("database backed up", extra={"file": target.name})
        return target
