# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
