# BuzzTap

The most useful AI tools and automation news, ranked by AI, approved on Telegram, posted to
Instagram and X. Nothing is published without an Approve tap.

**Status:** Phase 4 is built: draft, review and publish from Telegram. Instagram posts
only when `DRY_RUN=false` and the Instagram and Hostinger settings are filled in.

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

 Built now: collector, scoring, evaluator, digest, News bot, drafting, publishing, app,
            storage, ops (Kuma, alerts), llm, doctor, sources loader, settings, logging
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
```

`collect --force` ignores refresh intervals. `FETCH_SPACING_SEC` sets the pause between
requests (5-10 seconds is polite). While `run` is active it collects hourly at `:05` and
expires old items at `:40`, and evaluates and sends a digest every `EVAL_EVERY_HOURS` at
`:15` (no digest in quiet hours).

Bot commands: `/top /status /stats /feeds /reload /pause /resume /quiet on|off /help`.
Run only one copy of the app per bot.

**Drafts:** ✍️ writes the X text and Instagram caption and draws a 1080x1350 card.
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
`--ftp-write` writes and deletes a test file (only with `DRY_RUN=false`). Of the four Kuma
monitors, only **Alive** is pushed.

## Test

```bash
uv run pytest --cov
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

## Server (Docker)

```bash
cp .env.example .env && nano .env && chmod 600 .env
mkdir -p data
id -u; id -g     # if not 1000, add BUZZTAP_UID and BUZZTAP_GID to .env
docker compose up -d --build
docker compose logs -f buzztap
docker compose run --rm buzztap python -m buzztap doctor --skip ig,ftp
docker compose kill -s HUP buzztap      # reload sources.yaml after editing it
```
