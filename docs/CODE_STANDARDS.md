# BuzzTap code standards (every phase)

Goal: anyone opening this repo understands it in 10 minutes, and it follows standard Python and
industry practice.

## Standards

- PEP 8 (style), PEP 257 with Google-style docstrings, PEP 484 type hints.
- 12-Factor App: config in env/YAML, stateless process, logs to stdout, disposable container.
- SOLID and clean-architecture basics: single responsibility, depend on interfaces, business
  logic separate from I/O.
- Conventional Commits, Semantic Versioning, and a CHANGELOG in "Keep a Changelog" format.
- OWASP basics: no secrets in code or logs, validate all external input (RSS, LLM output,
  Telegram callbacks), least privilege.

## Project layout

- `src/buzztap/`, `tests/`, `config/`, `docs/`; `pyproject.toml` is the single project config.
- Feature folders: `collector/`, `scoring/`, `evaluator/`, `telegram_bot/`, `drafting/`,
  `publishing/`, `ops/` (each added in the phase that needs it).
- Flow: config → collector → filters/scoring → evaluator → digest/bot → drafting → publishing →
  ops. No circular imports.
- Root README: one-screen architecture diagram, "where to find what" table, setup/run/test
  commands. Each folder has a short README.
- External clients (LLM, Telegram, HTTP, FTP, DB) sit behind small interfaces and are injected.

## Readability

- Code reads top-down: high-level function first, helpers below.
- Descriptive names (`fetch_feed`, `score_item`, `is_blocked`), early returns, no deep nesting.
- Functions of about 40 lines at most, files of about 300. Full type hints; Pydantic models for
  config and data.
- Docstrings on public functions (purpose, args, returns, side effects). Comments explain why.
- No magic numbers or strings: values come from `sources.yaml`, `.env` or named constants.

## Reliability and ops

- Specific exceptions with helpful messages. Retries with exponential backoff only at
  external-call edges. Idempotent publishing.
- Structured JSON logging to stdout with context (`query_id`, `news_id`). Never log secrets.
- Docker: multi-stage build, slim base, non-root user, pinned versions, healthcheck.

## Quality gates

- ruff (lint and format), mypy (strict), pytest with coverage, pre-commit hooks for all.
- Dependencies pinned in `uv.lock`; `pip-audit` for known vulnerabilities.
- Unit tests for all logic (80% or more on filters, scoring, dedupe and publishing) and a few
  integration tests with mocked clients.
- GitHub Actions runs lint, type check, tests and audit on every push.
- Each phase ends with every check passing, a README update and a CHANGELOG entry.

## Commits

- Several small milestone commits per phase, each passing the checks on its own.
- No `Co-Authored-By` trailer.
