"""The live sources config, reloadable without a restart."""

import logging
from pathlib import Path

from buzztap.sources.loader import LoadedSources, SourcesError, load_sources

log = logging.getLogger(__name__)

_SHORT_HASH = 12


class SourcesHolder:
    """Holds the current config. A failed reload keeps the last good one."""

    def __init__(self, path: Path | str) -> None:
        """Remember where the file is; nothing is read until `load`."""
        self.path = Path(path)
        self._current: LoadedSources | None = None

    @property
    def current(self) -> LoadedSources:
        """The config in use.

        Raises:
            RuntimeError: `load` has not succeeded yet.
        """
        if self._current is None:
            raise RuntimeError("sources are not loaded yet")
        return self._current

    def load(self) -> LoadedSources:
        """Load the file and make it current.

        Returns:
            The loaded config.

        Raises:
            SourcesError: The file is invalid; the current config is unchanged.
        """
        loaded = load_sources(self.path)
        self._current = loaded
        for warning in loaded.warnings:
            log.warning("sources warning: %s", warning)
        log.info(
            "sources loaded",
            extra={
                "sha256": loaded.sha256[:_SHORT_HASH],
                "active_queries": len(loaded.config.active_queries),
            },
        )
        return loaded

    def reload(self) -> tuple[bool, str]:
        """Reload the file without raising.

        Returns:
            Whether it worked, and a message suitable for the owner.
        """
        previous = self._current.sha256 if self._current else None
        try:
            loaded = self.load()
        except SourcesError as exc:
            log.error("sources reload failed, keeping the previous config: %s", exc)
            return False, str(exc)
        changed = "changed" if loaded.sha256 != previous else "unchanged"
        count = len(loaded.config.active_queries)
        return True, f"reloaded ({changed}): {count} active queries"
