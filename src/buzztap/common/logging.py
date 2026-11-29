"""Structured logging to stdout, with context fields and secret redaction."""

import json
import logging
import sys
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

from buzztap.common.redaction import Redactor

# These log full request URLs, and Telegram puts the bot token in the path.
QUIET_LOGGERS = ("httpx", "httpcore", "openai")
_STANDARD_ATTRS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}
_context: ContextVar[dict[str, object] | None] = ContextVar("log_context", default=None)


@contextmanager
def log_context(**fields: object) -> Iterator[None]:
    """Add fields such as `query_id` or `news_id` to every log line inside the block."""
    token = _context.set({**(_context.get() or {}), **fields})
    try:
        yield
    finally:
        _context.reset(token)


def _extra_fields(record: logging.LogRecord) -> dict[str, object]:
    extras = {k: v for k, v in vars(record).items() if k not in _STANDARD_ATTRS}
    return {**(_context.get() or {}), **extras}


class JsonFormatter(logging.Formatter):
    """One JSON object per line."""

    def __init__(self, redact: Redactor) -> None:
        """Use `redact` on every line."""
        super().__init__()
        self._redact = redact

    def format(self, record: logging.LogRecord) -> str:
        """Serialise first, then redact, so messages, fields and tracebacks are covered."""
        stamp = datetime.fromtimestamp(record.created, UTC)
        payload: dict[str, object] = {
            "ts": stamp.isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            **_extra_fields(record),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return self._redact(json.dumps(payload, default=str, ensure_ascii=False))


class ConsoleFormatter(logging.Formatter):
    """Readable lines for a terminal."""

    def __init__(self, redact: Redactor) -> None:
        """Use `redact` on every line."""
        super().__init__()
        self._redact = redact

    def format(self, record: logging.LogRecord) -> str:
        """Format one record."""
        stamp = datetime.fromtimestamp(record.created).astimezone().strftime("%H:%M:%S")
        line = f"{stamp} {record.levelname:<7} {record.name}: {record.getMessage()}"
        extras = _extra_fields(record)
        if extras:
            line += " " + " ".join(f"{k}={v}" for k, v in extras.items())
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return self._redact(line)


def configure_logging(
    level: str = "INFO", secrets: Iterable[str] = (), json_logs: bool | None = None
) -> None:
    """Send all logs to stdout.

    Args:
        level: Root log level.
        secrets: Values to mask.
        json_logs: Force JSON on or off; by default JSON unless stdout is a terminal.

    Side effects:
        Replaces the root logger's handlers.
    """
    if json_logs is None:
        json_logs = not sys.stdout.isatty()
    redact = Redactor(secrets)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(redact) if json_logs else ConsoleFormatter(redact))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
