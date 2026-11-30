"""Wire the evaluator, the digest and the bot."""

from dataclasses import dataclass
from datetime import timedelta

from buzztap.app.parts import Parts
from buzztap.app.publishing_wiring import Publishing, build_publishing
from buzztap.app.studio import build_drafter, build_news_bot
from buzztap.clients.kuma import KumaClient
from buzztap.clients.telegram import TelegramClient
from buzztap.digest.selection import SelectionRules
from buzztap.digest.service import DigestConfig, DigestService
from buzztap.evaluator.service import Evaluator
from buzztap.llm.client import MAX_CALL_TOKENS
from buzztap.storage.control import SqliteControlStore
from buzztap.storage.digests import SqliteDigestStore
from buzztap.storage.evaluations import SqliteEvaluationStore
from buzztap.telegram_bot.bot import BotApp


@dataclass(frozen=True)
class Pipeline:
    """Everything that turns stored news into a Telegram digest."""

    evaluator: Evaluator
    digest: DigestService
    bot: BotApp | None
    publishing: Publishing

    async def evaluate_and_digest(self) -> None:
        """The two-hourly job. Older evaluated stories are sent even if this evaluation fails."""
        await self.evaluator.run()
        await self.digest.run()


def build_pipeline(parts: Parts) -> Pipeline:
    """Assemble the pipeline with SQLite storage and real clients."""
    evaluator = Evaluator(
        parts.sources,
        SqliteEvaluationStore(parts.database),
        parts.llm,
        KumaClient(parts.http),
        parts.settings.KUMA_PUSH_EVALUATOR.get_secret_value(),
        max_call_tokens=MAX_CALL_TOKENS,
    )
    digest = _build_digest(parts)
    publishing = build_publishing(parts)
    bot = build_news_bot(parts, digest, build_drafter(parts), publishing.publisher)
    return Pipeline(evaluator, digest, bot, publishing)


def _build_digest(parts: Parts) -> DigestService:
    settings = parts.settings

    def rules() -> SelectionRules:
        # Read on every run so a reloaded sources file takes effect.
        return SelectionRules(
            min_final=settings.DIGEST_MIN_FINAL,
            min_usefulness=settings.USEFULNESS_MIN,
            min_credibility=settings.CREDIBILITY_MIN,
            max_items=settings.DIGEST_MAX_ITEMS,
            fuzzy_threshold=settings.FUZZY_THRESHOLD,
            india_only_per_10=parts.sources.current.config.mix.india_only_per_10,
        )

    config = DigestConfig(
        chat_id=settings.TELEGRAM_ALLOWED_CHAT_ID,
        dedupe_window=timedelta(hours=settings.DEDUPE_WINDOW_H),
        local_time=lambda moment: moment.astimezone(settings.zone),
        is_quiet=settings.in_quiet_hours,
    )
    return DigestService(
        SqliteDigestStore(parts.database),
        SqliteControlStore(parts.database),
        TelegramClient(parts.http, settings.TG_NEWS_BOT_TOKEN.get_secret_value()),
        rules,
        config,
    )
