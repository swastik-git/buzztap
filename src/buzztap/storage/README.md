# storage

SQLite (WAL mode). Other layers depend on small interfaces, not on these classes.

| File | Holds |
|---|---|
| `database.py` | Connection, health checks, key-value table |
| `migrator.py` | Applies `migrations/NNN_*.sql` once, atomically |
| `alert_log.py` | Alert rate-limit records |
| `llm_usage.py` | Per-day LLM request and token counts |
| `migrations/` | Never edit an applied file; add the next number |
