# Architecture

## Layers

Dependencies point downwards; a test fails on any import cycle.

```
cli                              arguments and exit codes
app, doctor                      composition: build concrete objects and inject them
collector, llm, ops              workflows, written against interfaces (ports.py)
scoring                          pure rules: filters, scores, similarity
clients, storage                 adapters: HTTP, Telegram, Kuma, FTPS, models, SQLite
config, sources, domain, common  settings, sources.yaml, shared data, helpers
```

`ports.py` files declare the interfaces. `app/context.py` and the `factory.py` files are
where concrete implementations are chosen.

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
| Duplicate key is title plus publisher (trend term for Trends), not query plus domain | The spec's key merges different articles from one publisher (agreed with the owner) |
| The niche score is `rule_score`, used to rank before the AI step, not in the final score | The seven-factor formula has no niche term (agreed) |
| A `how-to` keyword counts only with an AI term or a product keyword | Words such as "tips" matched unrelated stories (agreed) |
| `collection` and `scoring_rules` added to `sources.yaml` | The factors had no points, and none may be hard-coded |
| Google Trends is parsed with ElementTree | `feedparser` keeps only the last news item |
| Language is detected from the writing script | No extra dependency (the spec allows it) |
| A near-duplicate is stored as `SKIPPED_DUP` at collection time | It still counts towards momentum |
| Extra `feed_state` table | Conditional requests, refresh intervals and backoff |

## Open points

- `outlook` also matches finance headlines ("weekend outlook"). Consider requiring AI
  context for it, or removing it from `sources.yaml`.
- Similar titles can be marked duplicates wrongly ("self-host n8n with Coolify" and
  "with Docker" pass the 85 threshold). `FUZZY_THRESHOLD` controls this.
- The 24 h cooldown and the fuzzy check against posted items arrive in Phase 2.
- A table for the thumbs up and down votes (Phase 2 migration).
- The strategy document's alert for 30% of queries returning nothing is not built; the
  "Feed has data" monitor covers a run with no items at all.
