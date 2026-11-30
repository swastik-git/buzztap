"""Instagram and Hostinger switch themselves on once their settings are complete."""

import pytest

from buzztap.telegram_bot.preview import DISABLED_NOTE, DRY_RUN_NOTE, mode_note
from tests.factories import make_settings

HOSTINGER = {
    "HOSTINGER_FTP_HOST": "ftp.example.com",
    "HOSTINGER_FTP_USER": "u",
    "HOSTINGER_FTP_PASS": "p",
    "MEDIA_BASE_URL": "https://media.example.com/buzztap",
}


def test_disabled_while_empty(tmp_path):
    settings = make_settings(tmp_path, DRY_RUN=False)
    assert not settings.instagram_enabled and not settings.hostinger_enabled
    assert settings.instagram_missing == ["IG_USER_ID", "IG_ACCESS_TOKEN"]


def test_enabled_once_complete(tmp_path):
    settings = make_settings(tmp_path, IG_USER_ID="7", IG_ACCESS_TOKEN="t", **HOSTINGER)
    assert settings.instagram_enabled and settings.hostinger_enabled


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("HOSTINGER_FTP_PASS", ""),
        ("HOSTINGER_FTP_DIR", " "),
        ("MEDIA_BASE_URL", "https://media.yourdomain.com/buzztap"),
    ],
)
def test_partial_or_example_values_stay_disabled(tmp_path, name, value):
    settings = make_settings(tmp_path, **{**HOSTINGER, name: value})
    assert settings.hostinger_missing == [name]


def test_preview_note_says_why_posting_is_off():
    assert mode_note(dry_run=True, enabled=True) == DRY_RUN_NOTE
    assert mode_note(dry_run=False, enabled=False) == DISABLED_NOTE
    assert mode_note(dry_run=False, enabled=True) == ""
