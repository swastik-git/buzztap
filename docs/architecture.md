# Architecture

## Layers

Dependencies point downwards; a test fails on any import cycle.

```
cli                              arguments and exit codes
app, doctor                      composition: build concrete objects and inject them
collector, evaluator, digest,    workflows, written against interfaces (ports.py)
drafting, publishing, telegram_bot, maintenance, llm, ops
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
| The digest is a readable list with full headlines and links, not the spec's table | Chosen by the owner; the table cut headlines to about 20 characters |
| No per-publisher or per-topic cap | Chosen by the owner (the spec has none) |
| "Skip all" marks the digest's stories `REJECTED` | Chosen by the owner |
| The score shown as "score" is the final score; `ai_score` is the AI factors alone | The spec does not define the AI column |
| `/pause` stops digests only | Collection and evaluation keep the data fresh |
| `/quiet off` lets digests arrive at night; `/quiet on` restores quiet hours | The spec does not define the argument |
| `mix.india_only_per_10` and an `evaluation` section added to `sources.yaml` | Numbers and flag lists must not be hard-coded |
| `death` and `tragedy` are defined as real people in the prompt | So "the death of email" is not skipped |
| Votes, digests and digest items have their own tables (migration 003) | The spec asks to store votes but defines no table |
| Google News stories are drafted from the headline and snippet | Their links open a script-only page; decoding it would need Google's private endpoint |
| Posts are English unless the story itself is in Hindi | Chosen by the owner |
| Article links are fetched only from public addresses, with a size limit | Feed links are untrusted, and the server has a cloud metadata address |
| Drafting is available before the 7-day quality gate ends | The owner asked for every phase; the gate stays the recommendation (`/stats`) |
| A `drafting` section added to `sources.yaml` | Output budget and template hashtags |
| A new draft supersedes the previous ready one | So only one preview can be approved |
| Hindi text shaping needs `libfribidi` | In the Docker image; Windows previews show some vowel marks out of place |
| Publishing keeps the draft locked when Instagram's answer is unknown | Reopening could post twice; recovery asks Instagram about the saved container |
| Recovery runs at startup and hourly at `:50` | The spec asks to check the container after a restart |
| A database index allows one live post per draft and platform | A second guard against double posting |
| `X_MODE=api` is not implemented | The spec asks for a stub only; the API is paid |
| Instagram calls are never retried automatically | A repeated publish could post twice |
| Instagram and Hostinger switch on when their settings are complete | Chosen by the owner: built now, used later |
| BuzzTap writes its own daily database backup | The server's backup script is left unchanged; add the folder to it when wanted |
| Cleanup deletes only cards inside BuzzTap's folders | A stored path or URL elsewhere is never removed |
| The feed review runs on odd ISO weeks | "Every other Sunday" without extra state |
| "No approved post" is suggested only after something was posted | Otherwise a digest-only period would suggest dropping every search |
| The n8n hand-off is one optional webhook | Failures are logged and never block a post |
| The article is looked up in the publisher's public feeds and sitemap | Google News descriptions hold only the headline |
| A found page is used only if its title matches the headline | The wrong article would put wrong facts in a post |
| The caption layout is assembled in code from named fields | Every post has the same structure, whichever model writes it |
| Direct feed posts are kept only if dated within 72 hours | Those feeds list years of posts |
| Visitors are stored with only their id, name and username, and get no reply | The owner asked to be told; the bot stays private |

## Open points

- `outlook` also matches finance headlines ("weekend outlook"). Consider requiring AI
  context for it, or removing it from `sources.yaml`.
- Similar titles can be marked duplicates wrongly ("self-host n8n with Coolify" and
  "with Docker" pass the 85 threshold). `FUZZY_THRESHOLD` controls this.
- One popular topic can fill a digest; a per-topic cap can be added if the votes show it.
- The strategy document's alert for 30% of queries returning nothing is not built; the
  "Feed has data" monitor covers a run with no items at all.
