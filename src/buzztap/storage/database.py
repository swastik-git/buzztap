"""The SQLite connection (WAL mode) and the key-value table."""

import sqlite3
from pathlib import Path

from buzztap.storage.migrator import MIGRATIONS_DIR, apply_migrations

BUSY_TIMEOUT_MS = 5000
_PRAGMAS = (
    f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}",
    "PRAGMA journal_mode=WAL",
    "PRAGMA foreign_keys=ON",
    "PRAGMA synchronous=NORMAL",
)


class Database:
    """One connection, used from the single asyncio thread."""

    def __init__(self, path: Path | str, migrations_dir: Path = MIGRATIONS_DIR) -> None:
        """Remember the location; the file is opened on first use."""
        self.path = Path(path)
        self.migrations_dir = migrations_dir
        self._conn: sqlite3.Connection | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        """The open connection (creates the file and folder if needed)."""
        if self._conn is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            for pragma in _PRAGMAS:
                conn.execute(pragma)
            self._conn = conn
        return self._conn

    def close(self) -> None:
        """Close the connection if open."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def migrate(self) -> list[str]:
        """Apply pending migrations and return their file names."""
        return apply_migrations(self.conn, self.migrations_dir)

    def ping(self) -> None:
        """Raise `sqlite3.Error` if the database cannot answer."""
        self.conn.execute("SELECT 1").fetchone()

    def integrity_check(self) -> str:
        """Return `ok` for a healthy file."""
        return str(self.conn.execute("PRAGMA quick_check").fetchone()[0])

    def journal_mode(self) -> str:
        """Return the journal mode, normally `wal`."""
        return str(self.conn.execute("PRAGMA journal_mode").fetchone()[0])

    def kv_get(self, key: str) -> str | None:
        """Read a value from the key-value table."""
        row = self.conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        return None if row is None else str(row["value"])

    def kv_set(self, key: str, value: str) -> None:
        """Insert or replace a value in the key-value table."""
        self.conn.execute(
            "INSERT INTO kv(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
