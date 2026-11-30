from buzztap.maintenance.backup import KEEP_BACKUPS, Backup
from buzztap.storage.database import Database
from buzztap.storage.maintenance import SqliteMaintenanceStore
from tests.news_factory import add_story


def test_backup_is_a_working_copy_and_old_ones_go(database, clock, tmp_path):
    add_story(database, clock, "Saved story")
    folder = tmp_path / "backups"
    backup = Backup(SqliteMaintenanceStore(database), folder, clock)
    for _ in range(KEEP_BACKUPS + 2):
        newest = backup.run()
        clock.advance(days=1)
    assert len(list(folder.iterdir())) == KEEP_BACKUPS
    copy = Database(newest)
    assert copy.integrity_check() == "ok"
    assert copy.conn.execute("SELECT title FROM news").fetchone()[0] == "Saved story"
    copy.close()
