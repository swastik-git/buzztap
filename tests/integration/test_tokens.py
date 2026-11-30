import asyncio
from datetime import timedelta

from buzztap.clients.instagram import InstagramError, Token
from buzztap.publishing.tokens import EXPIRY_KEY, TOKEN_KEY, TokenKeeper, current_token


class FakeInstagram:
    def __init__(self, error=None):
        self.error = error

    async def refresh_token(self):
        if self.error:
            raise self.error
        return Token(access_token="fresh", expires_in=int(timedelta(days=60).total_seconds()))


class FakeAlerter:
    def __init__(self):
        self.keys: list[str] = []

    async def alert(self, key, text, *, silent=False):
        self.keys.append(key)
        return True


def run(coroutine):
    return asyncio.run(coroutine)


def keeper(database, clock, instagram, configured=True):
    alerts = FakeAlerter()
    return TokenKeeper(database, instagram, alerts, configured=configured, clock=clock), alerts


def test_token_refresh_is_stored(database, clock):
    tokens, alerts = keeper(database, clock, FakeInstagram())
    assert current_token(database, "initial") == "initial"
    assert run(tokens.refresh())
    assert database.kv_get(TOKEN_KEY) == "fresh" and current_token(database, "initial") == "fresh"
    assert database.kv_get(EXPIRY_KEY) == "2027-01-30T12:00:00Z"
    assert not run(tokens.warn_if_expiring())
    clock.advance(days=54)
    assert run(tokens.warn_if_expiring()) and alerts.keys == ["ig_token_expiring"]


def test_failed_refresh_alerts(database, clock):
    database.kv_set(EXPIRY_KEY, "2026-12-03T12:00:00Z")
    tokens, alerts = keeper(database, clock, FakeInstagram(error=InstagramError("no")))
    assert not run(tokens.refresh())
    assert alerts.keys == ["ig_token_refresh", "ig_token_expiring"]


def test_unconfigured_token_jobs_do_nothing(database, clock):
    tokens, alerts = keeper(database, clock, FakeInstagram(), configured=False)
    assert not run(tokens.refresh()) and not run(tokens.warn_if_expiring())
    assert alerts.keys == []
