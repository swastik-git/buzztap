"""Ops logic against fakes of its interfaces."""

import asyncio
import sqlite3
from datetime import datetime, timedelta

from buzztap.common.redaction import Redactor
from buzztap.ops.alerts import AlertService
from buzztap.ops.heartbeat import Heartbeat
from tests.factories import OPS_TOKEN


class FakeSender:
    def __init__(self, *results: bool) -> None:
        self.results = list(results)
        self.messages: list[str] = []

    async def send_message(self, chat_id: str, text: str, *, silent: bool = False) -> bool:
        self.messages.append(text)
        return self.results.pop(0) if self.results else True


class FakeStore:
    def __init__(self, error: Exception | None = None) -> None:
        self.sent: dict[str, datetime] = {}
        self.released: list[str] = []
        self.error = error

    def claim(self, key: str, now: datetime, interval: timedelta):
        if self.error:
            raise self.error
        if key in self.sent and now - self.sent[key] < interval:
            return False, None
        self.sent[key] = now
        return True, None

    def release(self, key: str, previous: str | None) -> None:
        self.released.append(key)
        del self.sent[key]


class FakePusher:
    def __init__(self) -> None:
        self.pushes: list[tuple[str, str]] = []

    async def push(self, push_url, *, status="up", msg="OK", ping_ms=None) -> bool:
        self.pushes.append((status, msg))
        return True


class FakeProbe:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def ping(self) -> None:
        if self.error:
            raise self.error


def service(store, sender, clock):
    return AlertService(store, sender, "42", Redactor(), clock)


def test_alert_is_rate_limited_per_key(clock):
    sender = FakeSender()
    alerts = service(FakeStore(), sender, clock)

    async def scenario():
        results = [await alerts.alert("a", "one"), await alerts.alert("a", "two")]
        results.append(await alerts.alert("b", "other"))
        clock.advance(hours=1)
        results.append(await alerts.alert("a", "later"))
        return results

    assert asyncio.run(scenario()) == [True, False, True, True]
    assert len(sender.messages) == 3


def test_failed_send_releases_the_claim(clock):
    store = FakeStore()
    alerts = service(store, FakeSender(False, True), clock)

    async def scenario():
        return [await alerts.alert("a", "x"), await alerts.alert("a", "x")]

    assert asyncio.run(scenario()) == [False, True]
    assert store.released == ["a"]


def test_alert_text_is_redacted(clock):
    sender = FakeSender()
    alerts = service(FakeStore(), sender, clock)
    asyncio.run(alerts.alert("a", f"cannot reach /bot{OPS_TOKEN}/getMe"))
    assert OPS_TOKEN not in sender.messages[0]


def test_alert_still_sends_when_the_store_is_broken(clock):
    sender = FakeSender()
    alerts = service(FakeStore(sqlite3.OperationalError("locked")), sender, clock)
    assert asyncio.run(alerts.alert("a", "x")) is True
    assert len(sender.messages) == 1


def test_healthy_beat_writes_the_file_and_pushes_up(tmp_path):
    pusher = FakePusher()
    alive = tmp_path / "data" / ".alive"
    assert asyncio.run(Heartbeat(FakeProbe(), pusher, "url", alive).beat()) is True
    assert alive.exists() and pusher.pushes == [("up", "OK")]


def test_failed_check_pushes_down(tmp_path):
    pusher = FakePusher()
    alive = tmp_path / ".alive"
    heartbeat = Heartbeat(FakeProbe(sqlite3.OperationalError("disk")), pusher, "url", alive)
    assert asyncio.run(heartbeat.beat()) is False
    assert pusher.pushes[0][0] == "down" and not alive.exists()
