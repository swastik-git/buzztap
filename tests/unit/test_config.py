from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from buzztap.config import MissingSettingError, Settings, load_settings, require
from tests.factories import GROQ_KEY, OPS_TOKEN, ROOT, make_settings


def test_defaults_are_safe():
    settings = Settings(_env_file=None)
    assert settings.DRY_RUN is True
    assert settings.X_MODE == "intent"
    assert settings.trends_geos == ["US", "IN"]
    assert len(settings.or_models) == 3
    assert settings.skip_langs == set()


def test_reads_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        'DRY_RUN=false\nSKIP_LANGS=ta,ML\nBRAND_BG="#222222"\nLOG_LEVEL=debug\n', encoding="utf-8"
    )
    settings = load_settings(env)
    assert settings.DRY_RUN is False
    assert settings.skip_langs == {"ta", "ml"}
    assert settings.BRAND_BG == "#222222"
    assert settings.LOG_LEVEL == "DEBUG"


def test_example_env_file_is_valid():
    example = ROOT / ".env.example"
    assert example.is_file()
    settings = load_settings(example)
    assert settings.DRY_RUN is True
    assert settings.alive_file.name == ".alive"


def test_example_env_file_lists_every_setting():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    listed = {line.split("=")[0] for line in lines if "=" in line and not line.startswith("#")}
    # Paths come from Compose or defaults; the user agent rarely changes.
    optional = {"DB_PATH", "SOURCES_FILE", "ASSETS_DIR", "USER_AGENT"}
    assert set(Settings.model_fields) - optional == listed


@pytest.mark.parametrize(
    "overrides",
    [
        {"QUIET_HOURS": "25:00-07:30"},
        {"QUIET_HOURS": "23:30 to 07:30"},
        {"X_MODE": "auto"},
        {"TZ": "Asia/Nowhere"},
        {"TRENDS_GEOS": "US,GB"},
        {"BRAND_ACCENT": "orange"},
        {"OR_MODELS": "google/gemma-4-31b-it"},
        {"USEFULNESS_MIN": 140},
    ],
)
def test_bad_values_are_rejected(tmp_path, overrides):
    with pytest.raises(ValidationError):
        make_settings(tmp_path, **overrides)


@pytest.mark.parametrize(
    ("hour", "minute", "quiet"),
    [(23, 30, True), (2, 0, True), (7, 29, True), (7, 30, False), (23, 29, False)],
)
def test_quiet_hours_cross_midnight(settings, hour, minute, quiet):
    moment = datetime(2026, 12, 1, hour, minute, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert settings.in_quiet_hours(moment) is quiet


def test_quiet_hours_within_one_day(tmp_path):
    settings = make_settings(tmp_path, QUIET_HOURS="01:00-05:00")
    zone = ZoneInfo("Asia/Kolkata")
    assert settings.in_quiet_hours(datetime(2026, 12, 1, 3, 0, tzinfo=zone))
    assert not settings.in_quiet_hours(datetime(2026, 12, 1, 6, 0, tzinfo=zone))


def test_quiet_hours_convert_from_utc(settings):
    assert settings.in_quiet_hours(datetime(2026, 12, 1, 20, 0, tzinfo=ZoneInfo("UTC")))


def test_secrets_are_not_in_repr(settings):
    assert GROQ_KEY not in repr(settings) and OPS_TOKEN not in repr(settings)
    assert GROQ_KEY in settings.secret_values()


def test_require(settings):
    assert require(settings, "GROQ_API_KEY") == GROQ_KEY
    with pytest.raises(MissingSettingError, match="IG_ACCESS_TOKEN"):
        require(settings, "IG_ACCESS_TOKEN")
