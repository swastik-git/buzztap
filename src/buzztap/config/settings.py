"""Typed settings for every variable in build plan Section 11.

Feeds, keywords, rules and weights do not live here: they come from `config/sources.yaml`.
"""

import re
from datetime import datetime, time
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_QUIET_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)$")
_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_SUPPORTED_GEOS = {"US", "IN"}
_FREE_SUFFIX = ":free"

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
DEFAULT_OR_MODELS = (
    "nvidia/nemotron-3.5-lightning:free,google/gemma-4-31b-it:free,"
    "nvidia/nemotron-3-ultra-550b-a55b:free"
)

_HOSTINGER_FIELDS = (
    "HOSTINGER_FTP_HOST",
    "HOSTINGER_FTP_USER",
    "HOSTINGER_FTP_PASS",
    "HOSTINGER_FTP_DIR",
    "MEDIA_BASE_URL",
)
_PLACEHOLDER_DOMAIN = "yourdomain.com"


class MissingSettingError(RuntimeError):
    """A feature needs a setting that is empty."""


def split_csv(value: str) -> list[str]:
    """Split a comma list, dropping blanks."""
    return [part.strip() for part in value.split(",") if part.strip()]


class Settings(BaseSettings):
    """All settings. Secrets may be empty here; `doctor` and `require` report them."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=True
    )

    # Core
    TZ: str = "Asia/Kolkata"
    DRY_RUN: bool = True
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    DB_PATH: Path = Path("data/buzztap.db")

    # Sources and scoring
    SOURCES_FILE: Path = Path("config/sources.yaml")
    ASSETS_DIR: Path = Path("assets")
    TRENDS_GEOS: str = "US,IN"
    COLLECT_CRON_MINUTE: int = Field(5, ge=0, le=59)
    FETCH_SPACING_SEC: float = Field(7, ge=0, le=120)
    EVAL_EVERY_HOURS: int = Field(2, ge=1, le=24)
    MIN_TRAFFIC: int = Field(2000, ge=0)
    USEFULNESS_MIN: int = Field(40, ge=0, le=100)
    CREDIBILITY_MIN: int = Field(30, ge=0, le=100)
    DIGEST_MIN_FINAL: int = Field(60, ge=0, le=100)
    DIGEST_MAX_ITEMS: int = Field(8, ge=1, le=20)
    QUIET_HOURS: str = "23:30-07:30"
    EXPIRE_HOURS: int = Field(12, ge=1)
    DEDUPE_WINDOW_H: int = Field(24, ge=1)
    FUZZY_THRESHOLD: int = Field(85, ge=1, le=100)
    COOLDOWN_H: int = Field(24, ge=0)
    SKIP_LANGS: str = ""
    POST_STYLE: str = "clear global English, practical, no hype, max 2 emojis"

    # LLM
    GROQ_API_KEY: SecretStr = SecretStr("")
    GROQ_EVAL_MODEL: str = "openai/gpt-oss-20b"
    GROQ_DRAFT_MODEL: str = "openai/gpt-oss-120b"
    GROQ_FALLBACK_MODEL: str = "qwen/qwen3.8-27b"
    GROQ_REASONING_EFFORT: Literal["low", "medium", "high"] = "low"
    OPENROUTER_API_KEY: SecretStr = SecretStr("")
    OR_MODELS: str = DEFAULT_OR_MODELS
    LLM_DAILY_WARN_PCT: int = Field(80, ge=1, le=100)
    GROQ_DAILY_REQUESTS: int = Field(1000, ge=1)
    GROQ_DAILY_TOKENS: int = Field(200_000, ge=1)
    OR_DAILY_REQUESTS: int = Field(50, ge=1)

    # Telegram
    TG_NEWS_BOT_TOKEN: SecretStr = SecretStr("")
    TG_OPS_BOT_TOKEN: SecretStr = SecretStr("")
    TELEGRAM_ALLOWED_CHAT_ID: str = ""

    # Instagram and X
    IG_USER_ID: str = ""
    IG_ACCESS_TOKEN: SecretStr = SecretStr("")
    IG_API_VERSION: str = "v25.0"
    IG_HANDLE: str = "@buzztap"
    X_MODE: Literal["intent", "api"] = "intent"

    # Hostinger media
    HOSTINGER_FTP_HOST: str = ""
    HOSTINGER_FTP_PORT: int = Field(21, ge=1, le=65535)
    HOSTINGER_FTP_USER: str = ""
    HOSTINGER_FTP_PASS: SecretStr = SecretStr("")
    HOSTINGER_FTP_DIR: str = "/public_html/media/buzztap"
    MEDIA_BASE_URL: str = ""

    # Branding
    BRAND_BG: str = "#111111"
    BRAND_ACCENT: str = "#FF5A1F"
    BRAND_TEXT: str = "#FFFFFF"

    # Uptime Kuma push URLs (they contain tokens)
    KUMA_PUSH_ALIVE: SecretStr = SecretStr("")
    KUMA_PUSH_COLLECTOR: SecretStr = SecretStr("")
    KUMA_PUSH_FEED: SecretStr = SecretStr("")
    KUMA_PUSH_EVALUATOR: SecretStr = SecretStr("")

    # Optional n8n hook
    N8N_POST_WEBHOOK: SecretStr = SecretStr("")
    N8N_WEBHOOK_SECRET: SecretStr = SecretStr("")

    # Network
    HTTP_TIMEOUT_SEC: float = Field(10, gt=0)
    LLM_TIMEOUT_SEC: float = Field(45, gt=0)
    USER_AGENT: str = DEFAULT_USER_AGENT

    @field_validator("TZ")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown time zone {value!r}") from exc
        return value

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def _upper_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("QUIET_HOURS")
    @classmethod
    def _valid_quiet_hours(cls, value: str) -> str:
        if not _QUIET_RE.match(value.strip()):
            raise ValueError("expected HH:MM-HH:MM, for example 23:30-07:30")
        return value.strip()

    @field_validator("TRENDS_GEOS")
    @classmethod
    def _valid_geos(cls, value: str) -> str:
        unknown = [g for g in split_csv(value) if g.upper() not in _SUPPORTED_GEOS]
        if unknown:
            raise ValueError(f"unsupported geo(s) {unknown}; supported: US, IN")
        return value

    @field_validator("OR_MODELS")
    @classmethod
    def _only_free_models(cls, value: str) -> str:
        paid = [m for m in split_csv(value) if not m.endswith(_FREE_SUFFIX)]
        if paid:
            raise ValueError(
                f"every OpenRouter model must end in '{_FREE_SUFFIX}' (budget is zero): {paid}"
            )
        return value

    @field_validator("BRAND_BG", "BRAND_ACCENT", "BRAND_TEXT")
    @classmethod
    def _valid_colour(cls, value: str) -> str:
        if not _HEX_RE.match(value):
            raise ValueError("expected a colour like #FF5A1F")
        return value

    @property
    def zone(self) -> ZoneInfo:
        """The configured time zone."""
        return ZoneInfo(self.TZ)

    @property
    def trends_geos(self) -> list[str]:
        """Google Trends regions, upper case."""
        return [g.upper() for g in split_csv(self.TRENDS_GEOS)]

    @property
    def or_models(self) -> list[str]:
        """OpenRouter fallback models in order."""
        return split_csv(self.OR_MODELS)

    @property
    def skip_langs(self) -> set[str]:
        """Language codes to drop."""
        return {lang.lower() for lang in split_csv(self.SKIP_LANGS)}

    @property
    def quiet_hours(self) -> tuple[time, time]:
        """Start and end of the no-digest window, local time."""
        start, end = self.QUIET_HOURS.split("-")
        return time.fromisoformat(start), time.fromisoformat(end)

    @property
    def instagram_missing(self) -> list[str]:
        """Settings still needed before Instagram is enabled."""
        return self._missing("IG_USER_ID", "IG_ACCESS_TOKEN")

    @property
    def instagram_enabled(self) -> bool:
        """True once every Instagram setting is filled in."""
        return not self.instagram_missing

    @property
    def hostinger_missing(self) -> list[str]:
        """Settings still needed before Hostinger uploads are enabled."""
        missing = self._missing(*_HOSTINGER_FIELDS)
        # The example address of earlier `.env.example` files is not a real one.
        if _PLACEHOLDER_DOMAIN in self.MEDIA_BASE_URL:
            missing.append("MEDIA_BASE_URL")
        return missing

    @property
    def hostinger_enabled(self) -> bool:
        """True once every Hostinger setting is filled in."""
        return not self.hostinger_missing

    def _missing(self, *names: str) -> list[str]:
        values = ((name, getattr(self, name)) for name in names)
        return [
            name
            for name, value in values
            if not (value.get_secret_value() if isinstance(value, SecretStr) else value).strip()
        ]

    @property
    def cards_dir(self) -> Path:
        """Where image cards are written, next to the database."""
        return self.DB_PATH.parent / "cards"

    @property
    def alive_file(self) -> Path:
        """Heartbeat file read by the container healthcheck."""
        return self.DB_PATH.parent / ".alive"

    def in_quiet_hours(self, moment: datetime) -> bool:
        """Tell whether a moment is inside quiet hours.

        Args:
            moment: An aware datetime, or a naive one already in local time.

        Returns:
            True from the start time up to, but not including, the end time.
        """
        local = moment.astimezone(self.zone) if moment.tzinfo else moment
        start, end = self.quiet_hours
        now = local.time()
        if start <= end:
            return start <= now < end
        return now >= start or now < end

    def secret_values(self) -> list[str]:
        """Return every non-empty secret, for log redaction."""
        values = (getattr(self, name) for name in type(self).model_fields)
        return [v.get_secret_value() for v in values if isinstance(v, SecretStr) and v]


def require(settings: Settings, name: str) -> str:
    """Return a setting as text.

    Args:
        settings: Loaded settings.
        name: Field name, for example `GROQ_API_KEY`.

    Returns:
        The value (secrets are unwrapped).

    Raises:
        MissingSettingError: The value is empty.
    """
    value = getattr(settings, name)
    if isinstance(value, SecretStr):
        value = value.get_secret_value()
    if value in ("", None):
        raise MissingSettingError(f"{name} is not set (add it to .env)")
    return str(value)


def load_settings(env_file: str | Path | None = ".env") -> Settings:
    """Load settings from the environment and an optional env file.

    Raises:
        pydantic.ValidationError: A value is invalid.
    """
    return Settings(_env_file=env_file)
