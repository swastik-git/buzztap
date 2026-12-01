# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.9.0] - 2026-12-01

### Added

- The Ops bot reports each new person who messages the News bot, with the total so far.
- Migration `007_visitors.sql`.

## [0.8.0] - 2026-11-30

### Added

- Six publisher feeds enabled: OpenAI, Google AI, GitHub, n8n, Hacker News (AI) and
  Hugging Face. Their links open the article directly.
- `collection.direct_max_age_hours` (72): older or undated posts are ignored.

### Changed

- n8n and Hugging Face count as official sources.

## [0.7.0] - 2026-11-30

### Added

- The article is found on the publisher's own feed, search feed or sitemap and checked
  against the headline before it is used.
- Key points on the image card and a link to the source article in the preview.
- Migration `006_post_details.sql`.

### Changed

- Fuller posts: hook, summary, three key points, why it matters, a question and the source.
- The preview always shows both complete texts.
- Posts written from a headline only add no key points or claims.

## [0.6.0] - 2026-11-30

Phase 5: upkeep and deployment.

### Added

- Daily health line, hourly disk check, daily database backup and the `backup` command.
- Weekly cleanup of image cards older than 30 days, locally and on Hostinger.
- Fortnightly search review sent to the Ops bot.
- Optional n8n webhook for confirmed posts.
- Server, upkeep, go-live and troubleshooting runbook.

### Changed

- Instagram and Hostinger stay disabled until their settings are complete: no upload is
  attempted, previews say why posting is off, and `doctor` lists what is missing.

## [0.5.0] - 2026-11-30

Phase 4: publishing.

### Added

- Instagram publishing: quota check, container, status polling, publish and permalink.
- Exactly-once safety: draft lock, one live post per draft, saved container, recovery at
  startup and hourly.
- X share link with "I posted on X", and a 24-hour cooldown after any post.
- Weekly Instagram token refresh with warnings before expiry.
- Migration `005_publish.sql`; `pytest-xdist` for faster tests.

## [0.4.0] - 2026-11-30

Phase 3: drafting and preview.

### Added

- Drafts on ✍️: article text where the link allows it, model writing with a template fallback,
  post limits, a copied-wording check and warnings in the preview.
- 1080x1350 branded image card with bundled Noto Sans and Noto Sans Devanagari fonts.
- FTPS upload with a public URL check (skipped when `DRY_RUN=true`).
- Telegram preview with regenerate, edit by reply, reject and the X share link.
- Hindi posts for Hindi stories only.
- Migration `004_drafts.sql`; `drafting` section in `sources.yaml`; `ASSETS_DIR` setting.
- Dependencies `trafilatura` and `Pillow`; `libfribidi` in the Docker image.

## [0.3.0] - 2026-11-30

Phase 2: AI evaluation, Telegram digest and News bot.

### Added

- Batched AI evaluation with validated replies, risk flags, the seven-factor opportunity score
  and the Kuma "Evaluator" push.
- Digest of the best stories as a readable list: quality gates, India cap, fuzzy duplicate and
  cooldown checks, quiet hours, one message per run.
- News bot with 👍/👎 votes, "Skip all", and `/top /status /stats /feeds /reload /pause /resume
  /quiet /help`, answering only the owner's chat.
- Commands `evaluate --once` and `digest --once [--force]`; a two-hourly job.
- Migration `003_digests.sql`; `evaluation` and `mix.india_only_per_10` in `sources.yaml`.
- Dependency `python-telegram-bot` 21.

## [0.2.0] - 2026-11-30

Phase 1: collector, scoring and dedupe.

### Added

- Collector for the Google News searches, Google Trends (US and IN) and enabled direct feeds,
  with request spacing, conditional requests, backoff and per-feed statistics.
- Rule filters from `sources.yaml`: block, funding-only, academic-only, flags, niche keywords,
  intent boosts, India tag and source tiers.
- Rule scores: niche, momentum, novelty, credibility and monetisation.
- Exact and fuzzy duplicate handling, and expiry of old items.
- Commands `collect --once` and `feeds-report`; hourly collect and expire jobs.
- Kuma pushes for the Collector and "Feed has data" monitors.
- Migration `002_feed_state.sql`; `collection` and `scoring_rules` sections in `sources.yaml`.

### Changed

- Duplicate key is title plus publisher; `how-to` keywords need AI context.

## [0.1.0] - 2026-11-30

Phase 0: skeleton and operations.

### Added

- Typed settings from `.env`, with a guard that allows only free OpenRouter models.
- Strict loader and validator for `config/sources.yaml`, with reload that keeps the last good file.
- Structured JSON logging to stdout with context fields and secret redaction.
- SQLite in WAL mode with numbered migrations and the base schema.
- LLM client: Groq then OpenRouter fallback, JSON repair retry, usage and quota warnings.
- Operations: Uptime Kuma heartbeat and rate-limited alerts through the Ops bot.
- Commands `run`, `doctor` and `validate-sources`.
- Multi-stage Docker image and Compose service limited to 512 MB and half a CPU.
- Quality gates: ruff, strict mypy, pytest with coverage, pip-audit, pre-commit and CI.

### Changed

- `sources.yaml` gained tier scores, press-wire domains and the low-value domain penalty.
- `sources.yaml` gained C11 keywords, so India startup and language stories can qualify.
- Default Groq fallback model is `qwen/qwen3.8-27b`; `llama-3.3-70b-versatile` is no longer available.
