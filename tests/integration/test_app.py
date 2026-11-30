import asyncio
import logging

import httpx
import pytest
import respx

from buzztap.app.context import build_context
from buzztap.app.parts import Parts
from buzztap.app.runtime import reload_sources, run_app
from buzztap.app.scheduler import build_scheduler, guard_job
from buzztap.app.studio import build_drafter
from buzztap.sources.holder import SourcesHolder
from tests.factories import KUMA, OPS_TOKEN, SOURCES_PATH, make_settings

SEND = f"https://api.telegram.org/bot{OPS_TOKEN}/sendMessage"
PUSH = f"{KUMA}/api/push/alive123"


def loaded_sources(path=SOURCES_PATH) -> SourcesHolder:
    holder = SourcesHolder(path)
    holder.load()
    return holder


def with_context(settings, database, action, sources=None):
    async def go():
        context = build_context(settings, database, sources or loaded_sources())
        try:
            return await action(context)
        finally:
            await context.close()

    return asyncio.run(go())


def test_jobs_follow_the_build_plan_schedule(settings, database):
    async def jobs(context):
        scheduled = build_scheduler(context).get_jobs()
        return [(j.id, str(j.trigger)) for j in scheduled]

    scheduled = dict(with_context(settings, database, jobs))
    assert scheduled["alive"] == "interval[0:05:00]"
    assert scheduled["collect"] == "cron[minute='5']"
    assert scheduled["expire"] == "cron[minute='40']"
    assert scheduled["evaluate"] == "cron[hour='*/2', minute='15']"
    assert scheduled["recover"] == "cron[minute='50']"
    assert scheduled["token"] == "cron[day_of_week='sun', hour='3', minute='10']"
    assert scheduled["disk"] == "cron[minute='55']"
    assert scheduled["backup"] == "cron[hour='2', minute='0']"
    assert scheduled["health"] == "cron[hour='22', minute='0']"
    assert scheduled["cleanup"] == "cron[day_of_week='sun', hour='3', minute='30']"
    assert scheduled["review"] == "cron[week='*/2', day_of_week='sun', hour='10', minute='0']"


def test_upkeep_jobs_run(settings, database):
    async def run_all(context):
        jobs = {j.id: j for j in build_scheduler(context).get_jobs()}
        for name in ("disk", "backup", "cleanup"):
            await jobs[name].func()

    with respx.mock():
        with_context(settings, database, run_all)
    assert list((settings.DB_PATH.parent / "backups").glob("buzztap-*.db"))


@respx.mock
def test_app_beats_at_startup_and_stops_cleanly(tmp_path, database):
    # No news bot token: this test is about the scheduler.
    settings = make_settings(tmp_path, TG_NEWS_BOT_TOKEN="")
    route = respx.get(url__startswith=PUSH).respond(200, json={"ok": True})

    async def go():
        context = build_context(settings, database, loaded_sources())
        stop = asyncio.Event()
        app = asyncio.create_task(run_app(context, stop))
        async with asyncio.timeout(10):
            while not route.called:  # noqa: ASYNC110 - a mock cannot set an Event
                await asyncio.sleep(0.05)
        stop.set()
        await app
        return context

    context = asyncio.run(go())
    assert context.pipeline.bot is None
    assert settings.alive_file.exists()
    assert context.http.is_closed


@respx.mock
def test_a_telegram_outage_does_not_stop_the_app(settings, database):
    heartbeat = respx.get(url__startswith=PUSH).respond(200, json={"ok": True})
    respx.post(url__regex=r".*/getMe").mock(side_effect=httpx.ConnectError("down"))
    alert = respx.post(SEND).respond(200, json={"ok": True})

    async def go():
        context = build_context(settings, database, loaded_sources())
        stop = asyncio.Event()
        app = asyncio.create_task(run_app(context, stop))
        async with asyncio.timeout(20):
            while not (alert.called and heartbeat.called):  # noqa: ASYNC110
                await asyncio.sleep(0.05)
        stop.set()
        await app

    asyncio.run(go())
    assert b"news bot did not start" in alert.calls[0].request.content


@respx.mock
def test_crashed_job_is_reported_not_raised(settings, database, caplog):
    route = respx.post(SEND).respond(200, json={"ok": True})

    async def boom():
        raise ValueError("kaput")

    async def crash(context):
        await guard_job("collect", context.alerts, boom)()

    with caplog.at_level(logging.ERROR):
        with_context(settings, database, crash)
    assert b"collect" in route.calls[0].request.content
    assert "job failed" in caplog.text


@respx.mock
def test_bad_reload_alerts_and_keeps_old_config(tmp_path, settings, database):
    route = respx.post(SEND).respond(200, json={"ok": True})
    path = tmp_path / "sources.yaml"
    path.write_bytes(SOURCES_PATH.read_bytes())

    async def break_and_reload(context):
        path.write_text("broken: [", encoding="utf-8")
        await reload_sources(context.sources, context.alerts)
        return len(context.sources.current.config.active_queries)

    result = with_context(settings, database, break_and_reload, loaded_sources(path))
    assert result == 25 and route.call_count == 1


@pytest.mark.parametrize(("host", "uploads"), [("", False), ("ftp.example.com", True)])
def test_cards_are_uploaded_only_when_hostinger_is_set(tmp_path, database, host, uploads):
    settings = make_settings(
        tmp_path,
        DRY_RUN=False,
        HOSTINGER_FTP_HOST=host,
        HOSTINGER_FTP_USER="u",
        HOSTINGER_FTP_PASS="p",
        MEDIA_BASE_URL="https://media.example.com/buzztap",
    )

    async def studio(context):
        parts = Parts(
            settings, database, context.sources, context.http, context.llm, context.alerts
        )
        return build_drafter(parts)

    drafter = with_context(settings, database, studio)
    assert (drafter._studio.uploader is not None) is uploads
