"""Test data. Token values are fake but shaped like real ones, so redaction is exercised."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from buzztap.config import Settings

ROOT = Path(__file__).resolve().parent.parent
SOURCES_PATH = ROOT / "config" / "sources.yaml"
FIXTURES = ROOT / "tests" / "fixtures"

NEWS_TOKEN = "111111111:" + "A" * 35
OPS_TOKEN = "222222222:" + "B" * 35
GROQ_KEY = "gsk_" + "c" * 30
OR_KEY = "sk-or-" + "d" * 30
KUMA = "https://status.example.com"
ALIVE_URL = f"{KUMA}/api/push/alive123?status=up&msg=OK&ping="


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "DB_PATH": tmp_path / "data" / "test.db",
        "SOURCES_FILE": SOURCES_PATH,
        "TG_NEWS_BOT_TOKEN": NEWS_TOKEN,
        "TG_OPS_BOT_TOKEN": OPS_TOKEN,
        "TELEGRAM_ALLOWED_CHAT_ID": "42",
        "GROQ_API_KEY": GROQ_KEY,
        "OPENROUTER_API_KEY": OR_KEY,
        "KUMA_PUSH_ALIVE": ALIVE_URL,
        **overrides,
    }
    return Settings(_env_file=None, **values)


class FakeClock:
    def __init__(self) -> None:
        self.value = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.value

    def advance(self, **kwargs: float) -> None:
        self.value += timedelta(**kwargs)
