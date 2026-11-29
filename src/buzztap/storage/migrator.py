"""Numbered SQL migrations, each applied once, in one transaction."""

import hashlib
import logging
import re
import sqlite3
from pathlib import Path

from buzztap.common.clock import to_iso, utc_now

log = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_MIGRATION_RE = re.compile(r"^(\d{3})_[A-Za-z0-9_]+\.sql$")


class MigrationError(RuntimeError):
    """A migration is missing, edited, badly named or failed."""


def apply_migrations(conn: sqlite3.Connection, folder: Path) -> list[str]:
    """Apply every pending migration in version order.

    Args:
        conn: An autocommit connection.
        folder: Directory of `NNN_name.sql` files.

    Returns:
        Names of the files applied by this call.

    Raises:
        MigrationError: The files do not match what was applied, or SQL failed.
    """
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, "
        "name TEXT NOT NULL, sha256 TEXT NOT NULL, applied_at TEXT NOT NULL)"
    )
    rows = conn.execute("SELECT version, sha256 FROM schema_migrations")
    applied = {int(row[0]): str(row[1]) for row in rows}
    files = _find_migrations(folder)
    missing = sorted(set(applied) - set(files))
    if missing:
        raise MigrationError(f"applied migration(s) {missing} are missing from disk")

    done = []
    for version, file in sorted(files.items()):
        # Normalise line endings so a Windows checkout and a Linux one hash the same.
        sql = file.read_text(encoding="utf-8").replace("\r\n", "\n")
        digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        if version not in applied:
            _apply_one(conn, version, file.name, sql, digest)
            done.append(file.name)
        elif applied[version] != digest:
            raise MigrationError(
                f"{file.name} was edited after it was applied; add a new migration"
            )
    return done


def _find_migrations(folder: Path) -> dict[int, Path]:
    files: dict[int, Path] = {}
    for file in sorted(folder.glob("*.sql")):
        match = _MIGRATION_RE.match(file.name)
        if not match:
            raise MigrationError(f"bad migration file name: {file.name}")
        version = int(match.group(1))
        if version in files:
            raise MigrationError(f"two migrations have version {version}")
        files[version] = file
    return files


def _apply_one(conn: sqlite3.Connection, version: int, name: str, sql: str, digest: str) -> None:
    # executescript takes no parameters; every interpolated value is validated above
    # (integer version, regex-checked name, hex digest).
    record = (
        "INSERT INTO schema_migrations(version, name, sha256, applied_at) "  # noqa: S608
        f"VALUES ({version}, '{name}', '{digest}', '{to_iso(utc_now())}');"
    )
    try:
        conn.executescript(f"BEGIN IMMEDIATE;\n{sql}\n;{record}\nCOMMIT;")
    except sqlite3.Error as exc:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise MigrationError(f"{name} failed: {exc}") from exc
    log.info("migration applied", extra={"migration": name})
