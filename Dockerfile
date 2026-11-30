# Multi-arch: the base image covers amd64 and arm64, and nothing here is arch-specific.
# Versions are pinned; update them together with uv.lock.

# --- build: resolve exactly what uv.lock says into a virtualenv ---
FROM python:3.12.10-slim AS build

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
RUN pip install uv==0.13.10

# Dependencies first, so code changes reuse this layer.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

# --- runtime: no build tools, non-root ---
FROM python:3.12.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/app/.venv/bin:$PATH

WORKDIR /app
# libfribidi lets Pillow shape Hindi text correctly on image cards.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libfribidi0 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --no-create-home app && mkdir -p /data && chown app /data
COPY --from=build /app/.venv ./.venv
COPY config ./config
COPY assets ./assets
USER app

# The alive job rewrites this file every 5 minutes.
HEALTHCHECK --interval=5m --timeout=10s --start-period=1m --retries=1 \
    CMD python -c "import os,sys,time; p='/data/.alive'; sys.exit(0 if os.path.exists(p) and time.time()-os.path.getmtime(p)<900 else 1)"

CMD ["python", "-m", "buzztap", "run"]
