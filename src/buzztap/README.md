# buzztap package

| Folder | Role |
|---|---|
| `cli/` | `python -m buzztap` |
| `app/` | Running process: wiring, schedule, signals |
| `collector/` | Fetch, parse, deduplicate and store news |
| `scoring/` | Filter rules, rule scores and the opportunity score |
| `evaluator/` | The batched AI evaluation |
| `digest/` | Choosing and sending the digest |
| `telegram_bot/` | News bot commands, buttons and draft previews |
| `drafting/` | Post text and image card |
| `publishing/` | Instagram and X publishing |
| `maintenance/` | Health line, backups, cleanup, search review |
| `domain/` | Data shared between layers |
| `doctor/` | Setup checks |
| `llm/` | Model chain, JSON replies, quota |
| `ops/` | Alerts and heartbeat |
| `clients/` | Outside services |
| `storage/` | SQLite |
| `sources/` | `config/sources.yaml` loader |
| `config/` | Settings from `.env` |
| `common/` | Time, logging, redaction |

See [../../docs/architecture.md](../../docs/architecture.md).
