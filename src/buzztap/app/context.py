"""Composition root: the one place that builds the running app's objects."""

from dataclasses import dataclass
from datetime import timedelta

import httpx

from buzztap.app.parts import Parts
from buzztap.app.pipeline import Pipeline, build_pipeline
from buzztap.app.upkeep_wiring import Upkeep, build_upkeep
from buzztap.clients.http import make_client
from buzztap.clients.kuma import KumaClient
from buzztap.clients.telegram import TelegramClient
from buzztap.collector.expiry import ExpiryJob
from buzztap.collector.factory import build_collector
from buzztap.collector.service import CollectorService
from buzztap.common.redaction import Redactor
from buzztap.config import Settings
from buzztap.llm.client import LLMClient
from buzztap.llm.factory import build_llm_client
from buzztap.ops.alerts import AlertService
from buzztap.ops.heartbeat import Heartbeat
from buzztap.sources.holder import SourcesHolder
from buzztap.storage.alert_log import SqliteAlertLog
from buzztap.storage.database import Database
from buzztap.storage.llm_usage import SqliteUsageStore
from buzztap.storage.news import SqliteNewsStore


@dataclass(frozen=True)
class AppContext:
    """Everything the jobs use."""

    settings: Settings
    database: Database
    sources: SourcesHolder
    http: httpx.AsyncClient
    alerts: AlertService
    heartbeat: Heartbeat
    llm: LLMClient
    collector: CollectorService
    expiry: ExpiryJob
    pipeline: Pipeline
    upkeep: Upkeep

    async def close(self) -> None:
        """Release connections."""
        await self.llm.close()
        await self.http.aclose()
        self.database.close()


def build_alerts(settings: Settings, database: Database, http: httpx.AsyncClient) -> AlertService:
    """Alerts go through the Ops bot to the owner's chat."""
    return AlertService(
        SqliteAlertLog(database),
        TelegramClient(http, settings.TG_OPS_BOT_TOKEN.get_secret_value()),
        settings.TELEGRAM_ALLOWED_CHAT_ID,
        Redactor(settings.secret_values()),
    )


def build_context(settings: Settings, database: Database, sources: SourcesHolder) -> AppContext:
    """Wire concrete adapters into the logic. The database must be migrated."""
    http = make_client(settings)
    alerts = build_alerts(settings, database, http)
    heartbeat = Heartbeat(
        database,
        KumaClient(http),
        settings.KUMA_PUSH_ALIVE.get_secret_value(),
        settings.alive_file,
    )
    llm = build_llm_client(settings, SqliteUsageStore(database), alerts)
    parts = Parts(settings, database, sources, http, llm, alerts)
    pipeline = build_pipeline(parts)
    return AppContext(
        settings=settings,
        database=database,
        sources=sources,
        http=http,
        alerts=alerts,
        heartbeat=heartbeat,
        llm=llm,
        collector=build_collector(settings, database, sources, http),
        expiry=ExpiryJob(SqliteNewsStore(database), timedelta(hours=settings.EXPIRE_HOURS)),
        pipeline=pipeline,
        upkeep=build_upkeep(parts, pipeline.publishing.tokens),
    )
