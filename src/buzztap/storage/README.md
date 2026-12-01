# storage

SQLite (WAL mode). Other layers depend on small interfaces, not on these classes.

| File | Holds |
|---|---|
| `database.py` | Connection, health checks, key-value table |
| `migrator.py` | Applies `migrations/NNN_*.sql` once, atomically |
| `alert_log.py` | Alert rate-limit records |
| `llm_usage.py` | Per-day LLM request and token counts |
| `news.py` | News items and expiry |
| `feed_state.py`, `feed_stats.py` | Per-feed fetch state and daily counts |
| `evaluations.py`, `digests.py`, `control.py` | AI verdicts, digests and votes, owner switches |
| `drafts.py` | Drafts and pending edits |
| `posts.py` | Posts and the publishing lock |
| `maintenance.py` | Upkeep queries and the database backup |
| `visitors.py` | People who messaged the News bot |
| `migrations/` | Never edit an applied file; add the next number |
