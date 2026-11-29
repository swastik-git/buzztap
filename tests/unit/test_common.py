import json
import logging

import pytest

from buzztap.common.clock import to_iso
from buzztap.common.logging import configure_logging, log_context
from buzztap.common.redaction import Redactor
from tests.factories import GROQ_KEY, NEWS_TOKEN, OR_KEY, FakeClock


def test_to_iso_is_utc():
    assert to_iso(FakeClock()()) == "2026-12-01T12:00:00Z"


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        (f"https://api.telegram.org/bot{NEWS_TOKEN}/getMe", NEWS_TOKEN),
        (f"key {GROQ_KEY}", GROQ_KEY),
        (f"key {OR_KEY}", OR_KEY),
        ("https://graph.instagram.com/me?access_token=IGAAsecret123&fields=id", "IGAAsecret123"),
        ("https://status.example.com/api/push/Xy7TokenZ?status=up", "Xy7TokenZ"),
        ("Authorization: Bearer abcdefghijklmnop", "abcdefghijklmnop"),
    ],
)
def test_token_shapes_are_redacted_without_knowing_them(text, secret):
    assert secret not in Redactor()(text)


def test_known_secrets_are_redacted():
    assert Redactor(["hunter2-ftp-pass"])("login hunter2-ftp-pass ok") == "login <redacted> ok"


def test_json_logs_redact_message_fields_and_traceback(capsys):
    configure_logging("INFO", ["sup3r-secret-value"], json_logs=True)
    log = logging.getLogger("buzztap.test")
    try:
        raise ValueError("bad sup3r-secret-value")
    except ValueError:
        log.exception("failed with %s", "sup3r-secret-value", extra={"key": GROQ_KEY})
    line = capsys.readouterr().out.strip()
    assert "sup3r-secret-value" not in line and GROQ_KEY not in line
    payload = json.loads(line)
    assert payload["level"] == "ERROR" and payload["msg"] == "failed with <redacted>"


def test_secret_with_quotes_is_redacted_in_json_logs(capsys):
    secret = 'pa"ss\\word-123'
    configure_logging("INFO", [secret], json_logs=True)
    logging.getLogger("buzztap.test").info("password is %s", secret)
    assert "word-123" not in capsys.readouterr().out


def test_log_context_adds_fields_and_removes_them(capsys):
    configure_logging("INFO", json_logs=True)
    log = logging.getLogger("buzztap.test")
    with log_context(query_id="q01"), log_context(news_id=7):
        log.info("inside")
    log.info("outside")
    inside, outside = (json.loads(line) for line in capsys.readouterr().out.splitlines())
    assert (inside["query_id"], inside["news_id"]) == ("q01", 7)
    assert "query_id" not in outside


def test_console_format(capsys):
    configure_logging("INFO", [GROQ_KEY], json_logs=False)
    try:
        raise ValueError(GROQ_KEY)
    except ValueError:
        logging.getLogger("buzztap.test").warning("oops", extra={"n": 1}, exc_info=True)
    out = capsys.readouterr().out
    assert "WARNING" in out and "n=1" in out and GROQ_KEY not in out


def test_http_libraries_are_quiet():
    configure_logging("DEBUG", json_logs=True)
    assert logging.getLogger("httpx").level == logging.WARNING
