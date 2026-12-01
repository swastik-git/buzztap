"""Wire drafting and the News bot."""

import logging
from datetime import datetime

from buzztap.app.parts import Parts
from buzztap.clients.article import ArticleClient
from buzztap.clients.ftp import FtpTarget
from buzztap.clients.media import MediaUploader
from buzztap.clients.publisher_search import PublisherSearch
from buzztap.clients.telegram import TelegramClient
from buzztap.digest.service import DigestService
from buzztap.drafting.card import Brand, CardRenderer
from buzztap.drafting.service import Drafter, Studio
from buzztap.drafting.writer import CopyWriter
from buzztap.llm.client import MAX_CALL_TOKENS
from buzztap.publishing.service import Publisher
from buzztap.storage.control import SqliteControlStore
from buzztap.storage.digests import SqliteDigestStore
from buzztap.storage.drafts import SqliteDraftStore
from buzztap.storage.feed_stats import SqliteFeedStatsStore
from buzztap.storage.visitors import SqliteVisitorStore
from buzztap.telegram_bot.bot import BotApp, MessageHandlers, build_bot
from buzztap.telegram_bot.callbacks import Callbacks
from buzztap.telegram_bot.commands import CommandDeps, Commands
from buzztap.telegram_bot.draft_flow import DraftFlow, FlowDeps
from buzztap.telegram_bot.preview import mode_note
from buzztap.telegram_bot.publish_flow import PublishFlow
from buzztap.telegram_bot.visitors import VisitorWatch

log = logging.getLogger(__name__)


def build_drafter(parts: Parts) -> Drafter:
    """Assemble the drafter. Nothing is uploaded in dry-run mode or while Hostinger is unset."""
    settings, sources = parts.settings, parts.sources
    writer = CopyWriter(
        PublisherSearch(ArticleClient(parts.http)),
        parts.llm,
        settings.POST_STYLE,
        lambda: sources.current.config.drafting.template_hashtags,
        max_call_tokens=MAX_CALL_TOKENS,
        max_output_tokens=sources.current.config.drafting.max_output_tokens,
    )
    cards = CardRenderer(
        settings.ASSETS_DIR / "fonts",
        settings.cards_dir,
        Brand(settings.BRAND_BG, settings.BRAND_ACCENT, settings.BRAND_TEXT, settings.IG_HANDLE),
    )
    uploader = None
    if not settings.DRY_RUN and settings.hostinger_enabled:
        uploader = MediaUploader(
            FtpTarget.from_settings(settings), settings.MEDIA_BASE_URL, parts.http
        )
    store = SqliteDraftStore(parts.database)
    return Drafter(Studio(store, writer, cards, uploader, parts.alerts))


def build_news_bot(
    parts: Parts, digest: DigestService, drafter: Drafter, publisher: Publisher
) -> BotApp | None:
    """The bot needs a token and a numeric chat id; without them the app runs without it."""
    settings, database = parts.settings, parts.database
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
        sources=parts.sources,
        local_time=local_time,
        quiet_hours=settings.QUIET_HOURS,
    )
    sender = TelegramClient(parts.http, token)
    flow = DraftFlow(
        FlowDeps(
            drafter=drafter,
            notes=SqliteDraftStore(database),
            sender=sender,
            chat_id=chat,
            note=mode_note(
                dry_run=settings.DRY_RUN,
                enabled=settings.instagram_enabled and settings.hostinger_enabled,
            ),
        )
    )
    publishing = PublishFlow(publisher, sender, chat)
    callbacks = Callbacks(SqliteDigestStore(database), flow, publishing)
    handlers = _message_handlers(parts, chat, flow)
    return build_bot(token, int(chat), Commands(deps), callbacks, handlers)


def _message_handlers(parts: Parts, chat: str, flow: DraftFlow) -> MessageHandlers:
    """The owner's replies edit drafts; anyone else is reported through the Ops bot."""
    token = parts.settings.TG_OPS_BOT_TOKEN.get_secret_value()
    store = SqliteVisitorStore(parts.database)
    visitors = VisitorWatch(store, TelegramClient(parts.http, token), chat)
    return MessageHandlers(reply=flow.apply_edit, visitor=visitors.seen)
