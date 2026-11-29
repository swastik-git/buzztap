# buzztap package

| Folder | Role |
|---|---|
| `cli/` | `python -m buzztap` |
| `app/` | Running process: wiring, schedule, signals |
| `doctor/` | Setup checks |
| `llm/` | Model chain, JSON replies, quota |
| `ops/` | Alerts and heartbeat |
| `clients/` | Outside services |
| `storage/` | SQLite |
| `sources/` | `config/sources.yaml` loader |
| `config/` | Settings from `.env` |
| `common/` | Time, logging, redaction |

Later phases add `collector/`, `scoring/`, `evaluator/`, `telegram_bot/`, `drafting/` and
`publishing/`. See [../../docs/architecture.md](../../docs/architecture.md).
