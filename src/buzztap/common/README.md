# common

Helpers with no business logic, usable from any layer.

| File | Holds |
|---|---|
| `clock.py` | `utc_now`, `to_iso`, the injectable `Clock` type |
| `redaction.py` | `Redactor`: masks secrets and token shapes |
| `logging.py` | JSON or console logs to stdout, `log_context` fields |
