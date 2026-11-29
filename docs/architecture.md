# Architecture

## Layers

Dependencies point downwards; a test fails on any import cycle.

```
cli                      arguments and exit codes
app, doctor              composition: build concrete objects and inject them
llm, ops                 business logic, written against interfaces (ports.py)
clients, storage         adapters: HTTP, Telegram, Kuma, FTPS, model APIs, SQLite
config, sources, common  settings, sources.yaml, time, logging, redaction
```

`ops/ports.py` and `llm/ports.py` declare the interfaces. `app/context.py` and
`llm/factory.py` are where concrete implementations are chosen.

## Decisions that differ from the build plan

| Decision | Reason |
|---|---|
| `src/buzztap/` with feature folders instead of flat modules | Code standards |
| `uv.lock` and `pyproject.toml` instead of `requirements.txt` | Code standards |
| `openai` held below version 3 | Version 3 uses a second HTTP library that `respx` cannot mock |
| `tzdata` added to dependencies | `Asia/Kolkata` on Windows and slim images |
| Groq fallback model is `qwen/qwen3.8-27b` | `llama-3.3-70b-versatile` is no longer offered by Groq |
| Tier scores, press-wire domains and the low-value penalty added to `sources.yaml` | The YAML lacked these numbers, and none may be hard-coded |
| Extra `.env` keys for timeouts, FTP port and daily LLM limits | Needed by Phase 0 features |
| Timestamps and LLM quota days stored in UTC | Provider quotas reset on UTC (check the consoles) |
| `doctor --ftp-write` does not check the public image URL yet | Needs Pillow, which arrives in Phase 3 |

## Open points for later phases

- `dedupe_key` as specified would merge two articles from one publisher and query (Phase 1).
- How the niche score relates to the final score (Phase 1 and 2).
- A table for the thumbs up and down votes (Phase 2 migration).
