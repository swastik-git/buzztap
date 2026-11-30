# collector

Runs hourly (`COLLECT_CRON_MINUTE`), or on demand with `collect --once`.

```
plan (which feeds are due) -> fetch -> parse -> filter + score -> dedupe -> store -> Kuma
```

| File | Holds |
|---|---|
| `service.py` | One run: spacing, backoff, statistics, heartbeats |
| `plan.py` | Searches, Trends and direct feeds, and when each is due |
| `fetcher.py` | Conditional, size-limited downloads |
| `parsers.py`, `trends.py` | RSS and Trends XML into validated items |
| `processor.py`, `record.py` | Filters, near-duplicates, momentum, the stored record |
| `dedupe.py` | Exact duplicate keys |
| `expiry.py` | Marks old unfinished items `EXPIRED` |
| `ports.py`, `results.py` | Interfaces and result types |
| `factory.py` | Wiring to SQLite and the network |
| `report.py` | Text tables for the command line and `/feeds` |

A near-duplicate (title similarity at or above `FUZZY_THRESHOLD` within `DEDUPE_WINDOW_H`) is
stored as `SKIPPED_DUP` and counts towards the first story's momentum.
