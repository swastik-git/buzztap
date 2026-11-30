# maintenance

| File | Holds | Runs |
|---|---|---|
| `health.py` | Daily health line (silent) and disk check | 22:00; disk hourly |
| `cleanup.py` | Deletes cards older than 30 days | Sunday 03:30 |
| `backup.py` | SQLite online backup, newest 7 kept | 02:00 and `backup` |
| `review.py` | Search suggestions to the Ops bot | Every other Sunday 10:00 |

Backups go to `data/backups/`. To include them in a server backup script, add the folder to the
files it uploads.
