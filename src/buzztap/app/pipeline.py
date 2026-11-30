"""Wire the evaluator, the digest and the bot."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx

from buzztap.clients.kuma import KumaClient
from buzztap.clients.telegram import TelegramClient
from buzztap.config import Settings
from buzztap.digest.selection import SelectionRules
from buzztap.digest.service import DigestConfig, DigestService
from buzztap.evaluator.service import Evaluator
from buzztap.llm.client import MAX_CALL_TOKENS, LLMClient
from buzztap.sources.holder import SourcesHolder
from buzztap.storage.control import SqliteControlStore
from buzztap.storage.database import Database
from buzztap.storage.digests import SqliteDigestStore
from buzztap.storage.evaluations import SqliteEvaluationStore
from buzztap.storage.feed_stats import SqliteFeedStatsStore
from buzztap.telegram_bot.bot import BotApp, build_bot
from buzztap.telegram_bot.callbacks import Callbacks
from buzztap.telegram_bot.commands import CommandDeps, Commands

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Pipeline:
    """Everything that turns stored news into a Telegram digest."""

    evaluator: Evaluator
    digest: DigestService
    bot: BotApp | None

    async def evaluate_and_digest(self) -> None:
        """The two-hourly job. Older evaluated stories are sent even if this evaluation fails."""
        await self.evaluator.run()
        await self.digest.run()


def build_pipeline(
    settings: Settings,
    database: Database,
    sources: SourcesHolder,
    http: httpx.AsyncClient,
    llm: LLMClient,
) -> Pipeline:
    """Assemble the pipeline with SQLite storage and real clients."""
    evaluator = Evaluator(
        sources,
        SqliteEvaluationStore(database),
        llm,
        KumaClient(http),
        settings.KUMA_PUSH_EVALUATOR.get_secret_value(),
        max_call_tokens=MAX_CALL_TOKENS,
    )
    digest = _build_digest(settings, database, sources, http)
    return Pipeline(evaluator, digest, _build_news_bot(settings, database, sources, digest))


def _build_digest(
    settings: Settings, database: Database, sources: SourcesHolder, http: httpx.AsyncClient
) -> DigestService:
    def rules() -> SelectionRules:
        # Read on every run so a reloaded sources file takes effect.
        return SelectionRules(
            min_final=settings.DIGEST_MIN_FINAL,
            min_usefulness=settings.USEFULNESS_MIN,
            min_credibility=settings.CREDIBILITY_MIN,
            max_items=settings.DIGEST_MAX_ITEMS,
            fuzzy_threshold=settings.FUZZY_THRESHOLD,
            india_only_per_10=sources.current.config.mix.india_only_per_10,
        )

    config = DigestConfig(
        chat_id=settings.TELEGRAM_ALLOWED_CHAT_ID,
        dedupe_window=timedelta(hours=settings.DEDUPE_WINDOW_H),
        local_time=lambda moment: moment.astimezone(settings.zone),
        is_quiet=settings.in_quiet_hours,
    )
    return DigestService(
        SqliteDigestStore(database),
        SqliteControlStore(database),
        TelegramClient(http, settings.TG_NEWS_BOT_TOKEN.get_secret_value()),
        rules,
        config,
    )


def _build_news_bot(
    settings: Settings, database: Database, sources: SourcesHolder, digest: DigestService
) -> BotApp | None:
    """The bot needs a token and a numeric chat id; without them the app runs without it."""
    token = settings.TG_NEWS_BOT_TOKEN.get_secret_value()
    chat = settings.TELEGRAM_ALLOWED_CHAT_ID.strip()
    if not token or not chat.lstrip("-").isdigit():
        log.warning("news bot disabled: set TG_NEWS_BOT_TOKEN and a numeric chat id")
        return None

    def local_time(moment: datetime) -> datetime:
        return moment.astimezone(settings.zone)

    deps = CommandDeps(
        store=SqliteControlStore(database),
        feeds=SqliteFeedStatsStore(database),
        top=digest,
        sources=sources,
        local_time=local_time,
        quiet_hours=settings.QUIET_HOURS,
    )
    return build_bot(token, int(chat), Commands(deps), Callbacks(SqliteDigestStore(database)))
