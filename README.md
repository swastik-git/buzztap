# BuzzTap

The most useful AI tools and automation news, ranked by AI, approved on Telegram, posted to
Instagram and X. Nothing is published without an Approve tap.

**Status:** all phases (0-5) are built. Instagram posts only when `DRY_RUN=false` and the
Instagram and Hostinger settings are filled in.

## Architecture

```
 config/sources.yaml   .env
          |              |
          v              v
 collector -> filters + scoring -> evaluator -> digest + bot -> drafting -> publishing
 (Phase 1)      (Phase 1)          (Phase 2)      (Phase 2)     (Phase 3)    (Phase 4)
                                        |                            |
                                        v                            v
                          llm: Groq -> OpenRouter free       Hostinger, Instagram

 Around it: maintenance (health, backups, cleanup, review), storage, ops (Kuma, alerts),
            llm, doctor, sources loader, settings, logging
```

One Python process in one container (512 MB, half a CPU).

## Where to find what

| I want to | Look at |
|---|---|
| Change feeds, keywords, rules or weights | [config/sources.yaml](config/sources.yaml) |
| Set keys, tokens and limits | [.env.example](.env.example) |
| Understand the code layout | [src/buzztap/README.md](src/buzztap/README.md) |
| See how items are filtered and scored | [src/buzztap/scoring/README.md](src/buzztap/scoring/README.md) |
| See layers and decisions | [docs/architecture.md](docs/architecture.md) |
| Read the specification | [docs/BuzzTap-Build-Plan.pdf](docs/BuzzTap-Build-Plan.pdf) |
| Follow the code rules | [docs/CODE_STANDARDS.md](docs/CODE_STANDARDS.md) |
| See what changed | [CHANGELOG.md](CHANGELOG.md) |

## Setup

Needs [uv](https://docs.astral.sh/uv/), which also installs the right Python.

```bash
uv sync
uv run pre-commit install
cp .env.example .env        # fill it in; never commit it
```

## Run

```bash
uv run python -m buzztap validate-sources
uv run python -m buzztap doctor --skip ig,ftp
uv run python -m buzztap collect --once      # fetch due feeds (about 3 minutes)
uv run python -m buzztap feeds-report        # counts per feed, last 14 days
uv run python -m buzztap evaluate --once     # one AI batch of the best new stories
uv run python -m buzztap digest --once       # send a digest; --force ignores quiet hours
uv run python -m buzztap run                 # all jobs and the News bot; Ctrl+C to stop
uv run python -m buzztap backup              # dated copy of the database now
```

`collect --force` ignores refresh intervals. `FETCH_SPACING_SEC` sets the pause between
requests (5-10 seconds is polite). While `run` is active it collects hourly at `:05` and
expires old items at `:40`, and evaluates and sends a digest every `EVAL_EVERY_HOURS` at
`:15` (no digest in quiet hours).

Bot commands: `/top /status /stats /feeds /reload /pause /resume /quiet on|off /help`.
Run only one copy of the app per bot.

Anyone else who messages the News bot gets no reply; the Ops bot tells you once per
person, with the total so far.

**Drafts:** ✍️ writes the X text and Instagram caption (hook, summary, key points, why it
matters, a question and the source) and draws a 1080x1350 card. Google News gives only a
headline, so the article is looked up in the publisher's own feed or sitemap; if it cannot
be found, the post stays short and says so.
Posts are in English; only a story that is itself in Hindi gets a Hindi post. Use the
buttons to regenerate, edit (reply to the prompt) or reject. With `DRY_RUN=true` nothing is
uploaded.

**Publishing:** ✅ posts to Instagram exactly once, even if tapped twice. For X, open the
share link, post, then tap ✔ so the topic cools down. If Instagram does not confirm, the
app checks again every hour and after a restart; do not post by hand meanwhile.

Instagram and Hostinger are optional and stay disabled while their values are empty. To go
live: fill `IG_USER_ID`, `IG_ACCESS_TOKEN`, `HOSTINGER_FTP_*` and `MEDIA_BASE_URL` with
`DRY_RUN=false`, restart, and run `doctor`.

**Quality gate:** run digests for 7 days and tap 👍 or 👎 on each pick. `/stats` shows the
👍 share; the plan wants at least 50% before relying on drafts.

View stored news:

```bash
uv run python -m sqlite3 data/buzztap.db "SELECT status, rule_score, query_id, title FROM news ORDER BY rule_score DESC LIMIT 20"
```

`doctor` options: `--skip` takes `config,sources,db,groq,openrouter,telegram,ig,ftp,kuma`;
`--llm-ping` sends one tiny request per model; `--send-test` sends an Ops bot message;
`--ftp-write` writes and deletes a test file (only with `DRY_RUN=false`). Create the four
Kuma push monitors and put their URLs in `.env` (`KUMA_PUSH_*`).

## Test

```bash
uv run pytest --cov
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

## Server (Docker)

The container publishes no ports and uses its own Compose project, so it can share a host.
It is limited to 512 MB and half a CPU. Put the code in its own folder, for example
`~/buzztap`, then:

```bash
cp .env.example .env && nano .env && chmod 600 .env
mkdir -p data
id -u; id -g     # if not 1000, add BUZZTAP_UID and BUZZTAP_GID to .env
docker compose up -d --build
docker compose ps                       # wait for "healthy"
docker compose logs -f buzztap
docker compose run --rm buzztap python -m buzztap doctor
docker compose kill -s HUP buzztap      # reload sources.yaml after editing it
```

Run only one copy per Telegram bot: stop any local `run` before starting the server.

**Update:** copy the new code over the folder (keep `.env` and `data/`), then
`docker compose up -d --build`.
**Stop or remove:** `docker compose down` in this folder touches only BuzzTap.

## Upkeep

| When | Job |
|---|---|
| Every 5 minutes | Kuma "Alive" push and the container health file |
| Hourly at `:55` | Alert if less than 15% of the data disk is free |
| Daily 02:00 | Database backup to `data/backups/` (newest 7 kept) |
| Daily 22:00 | One silent health line to the Ops bot; Instagram token expiry check |
| Sunday 03:30 | Delete image cards older than 30 days |
| Every other Sunday 10:00 | Search review: which feeds to turn off or promote |

**Backups off the server:** add `~/buzztap/data/backups` to the files your own backup
script uploads. BuzzTap does not change that script.

**Restore:** `docker compose down`, copy a file from `data/backups/` over
`data/buzztap.db`, delete `data/buzztap.db-wal` and `-shm` if present, then
`docker compose up -d`.

**n8n (optional):** set `N8N_POST_WEBHOOK` (and `N8N_WEBHOOK_SECRET`, sent as the
`X-BuzzTap-Secret` header) to receive each confirmed Instagram post.

## Going live

Instagram and Hostinger switch on by themselves once their values are complete.

1. Run digests for 7 days and check `/stats` (aim for at least 50% 👍).
2. Keep `DRY_RUN=false` in the server's `.env` (with `true`, nothing is uploaded or posted).
3. Fill `IG_USER_ID`, `IG_ACCESS_TOKEN`, `HOSTINGER_FTP_*` and `MEDIA_BASE_URL`.
4. `docker compose up -d` to restart.
5. Run `doctor --ftp-write`, then approve one post and check it on Instagram.

## Troubleshooting

| Symptom | Check |
|---|---|
| Kuma "Alive" is red | `docker compose ps` and `logs`; is the host reaching Kuma? |
| No digest | Quiet hours, `/pause`, or nothing scored high enough (`/status`) |
| "Evaluator" is red | Model quota or a retired model: `doctor --llm-ping` |
| Bot ignores you | `TELEGRAM_ALLOWED_CHAT_ID`; only one running copy per bot |
| Post "not confirmed" | Wait for the hourly recovery; do not post by hand |
