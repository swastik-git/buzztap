import shutil
from datetime import timedelta

import pytest

from buzztap.storage.alert_log import SqliteAlertLog
from buzztap.storage.database import Database
from buzztap.storage.migrator import MIGRATIONS_DIR, MigrationError

TABLES = {
    "news",
    "drafts",
    "posts",
    "llm_usage",
    "kv",
    "alert_log",
    "feed_stats",
    "feed_state",
    "digests",
    "digest_items",
    "votes",
}
MIGRATIONS = [
    "001_init.sql",
    "002_feed_state.sql",
    "003_digests.sql",
    "004_drafts.sql",
    "005_publish.sql",
    "006_post_details.sql",
    "007_visitors.sql",
]
HOUR = timedelta(hours=1)


@pytest.fixture
def migrations(tmp_path):
    folder = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, folder)
    return folder


def test_migrate_creates_tables_once(tmp_path):
    db = Database(tmp_path / "x.db")
    assert db.migrate() == MIGRATIONS
    assert db.migrate() == []
    names = {r["name"] for r in db.conn.execute("SELECT name FROM sqlite_master")}
    assert names >= TABLES
    assert (db.journal_mode(), db.integrity_check()) == ("wal", "ok")
    db.ping()
    db.close()


def test_dedupe_key_is_unique_and_foreign_keys_are_on(database):
    insert = (
        "INSERT OR IGNORE INTO news(dedupe_key, title, first_seen_at) "
        "VALUES ('k', 't', '2026-12-01T00:00:00Z')"
    )
    assert database.conn.execute(insert).rowcount == 1
    assert database.conn.execute(insert).rowcount == 0
    assert database.conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_key_value(database):
    assert database.kv_get("paused") is None
    database.kv_set("paused", "1")
    database.kv_set("paused", "0")
    assert database.kv_get("paused") == "0"


def test_edited_migration_is_detected(tmp_path, migrations):
    db = Database(tmp_path / "x.db", migrations)
    db.migrate()
    file = migrations / "001_init.sql"
    file.write_text(file.read_text(encoding="utf-8") + "\n-- edited\n", encoding="utf-8")
    with pytest.raises(MigrationError, match="edited"):
        db.migrate()
    db.close()


def test_line_endings_do_not_count_as_an_edit(tmp_path, migrations):
    db = Database(tmp_path / "x.db", migrations)
    db.migrate()
    file = migrations / "001_init.sql"
    file.write_bytes(file.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert db.migrate() == []
    db.close()


def test_failed_migration_rolls_back_completely(tmp_path, migrations):
    (migrations / "008_bad.sql").write_text("CREATE TABLE half(x);\nNOT SQL;", encoding="utf-8")
    db = Database(tmp_path / "x.db", migrations)
    with pytest.raises(MigrationError, match="008_bad"):
        db.migrate()
    names = {r["name"] for r in db.conn.execute("SELECT name FROM sqlite_master")}
    assert "half" not in names and "news" in names
    assert not db.conn.in_transaction
    db.close()


@pytest.mark.parametrize(
    ("extra", "message"),
    [("notes.sql", "bad migration file name"), ("001_again.sql", "two migrations")],
)
def test_bad_migration_folders(tmp_path, migrations, extra, message):
    (migrations / extra).write_text("SELECT 1;", encoding="utf-8")
    db = Database(tmp_path / "x.db", migrations)
    with pytest.raises(MigrationError, match=message):
        db.migrate()
    db.close()


def test_deleted_migration_is_detected(tmp_path, migrations):
    db = Database(tmp_path / "x.db", migrations)
    db.migrate()
    (migrations / "001_init.sql").unlink()
    with pytest.raises(MigrationError, match="missing"):
        db.migrate()
    db.close()


def test_alert_claims(database, clock):
    store = SqliteAlertLog(database)
    assert store.claim("a", clock(), HOUR) == (True, None)
    assert store.claim("a", clock(), HOUR)[0] is False
    clock.advance(hours=1)
    claimed, previous = store.claim("a", clock(), HOUR)
    assert claimed and previous == "2026-12-01T12:00:00Z"
    store.release("a", previous)
    assert store.claim("a", clock(), HOUR)[0] is True
    store.release("a", None)
    assert store.claim("a", clock(), HOUR) == (True, None)
