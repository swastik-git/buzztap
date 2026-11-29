import logging

import pytest

from buzztap.config import Settings
from tests.factories import FakeClock, make_settings


@pytest.fixture(autouse=True)
def _isolate_environment(monkeypatch: pytest.MonkeyPatch):
    """A developer's real environment and logging setup must never leak between tests."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def database(settings):
    # Imported here so tests that need no database do not depend on the storage layer.
    from buzztap.storage.database import Database  # noqa: PLC0415

    db = Database(settings.DB_PATH)
    db.migrate()
    yield db
    db.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()
