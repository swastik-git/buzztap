"""Composition root: the one place that builds the running app's objects."""

from dataclasses import dataclass

import httpx

from buzztap.clients.http import make_client
from buzztap.clients.kuma import KumaClient
from buzztap.clients.telegram import TelegramClient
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
    return AppContext(settings, database, sources, http, alerts, heartbeat, llm)
