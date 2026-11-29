# BuzzTap

The most useful AI tools and automation news, ranked by AI, approved on Telegram, posted to
Instagram and X. Nothing is published without an Approve tap.

**Status:** Phase 0 (skeleton and operations) is built. Collection starts in Phase 1.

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

 Built now: app (schedule), storage (SQLite), ops (Kuma heartbeat, Telegram alerts),
            llm, doctor, sources loader, settings, logging
```

One Python process in one container (512 MB, half a CPU).

## Where to find what

| I want to | Look at |
|---|---|
| Change feeds, keywords, rules or weights | [config/sources.yaml](config/sources.yaml) |
| Set keys, tokens and limits | [.env.example](.env.example) |
| Understand the code layout | [src/buzztap/README.md](src/buzztap/README.md) |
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
uv run python -m buzztap run          # Ctrl+C to stop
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
