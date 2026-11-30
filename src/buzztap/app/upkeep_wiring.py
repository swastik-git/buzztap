"""Wire the scheduled upkeep jobs."""

from dataclasses import dataclass

from buzztap.app.parts import Parts
from buzztap.clients.ftp import FtpTarget
from buzztap.clients.media import MediaUploader
from buzztap.clients.telegram import TelegramClient
from buzztap.maintenance.backup import Backup
from buzztap.maintenance.cleanup import CardCleanup
from buzztap.maintenance.health import DailyHealth, DiskCheck, HealthDeps
from buzztap.maintenance.review import FeedReview
from buzztap.publishing.tokens import TokenKeeper
from buzztap.storage.llm_usage import SqliteUsageStore
from buzztap.storage.maintenance import SqliteMaintenanceStore

BACKUP_FOLDER = "backups"


@dataclass(frozen=True)
class Upkeep:
    """The upkeep jobs."""

    health: DailyHealth
    disk: DiskCheck
    cleanup: CardCleanup
    backup: Backup
    review: FeedReview


def build_upkeep(parts: Parts, tokens: TokenKeeper) -> Upkeep:
    """Assemble upkeep. Reports go to the Ops bot; Hostinger is untouched in dry-run mode."""
    settings = parts.settings
    store = SqliteMaintenanceStore(parts.database)
    ops_bot = TelegramClient(parts.http, settings.TG_OPS_BOT_TOKEN.get_secret_value())
    chat = settings.TELEGRAM_ALLOWED_CHAT_ID
    remote = None
    if not settings.DRY_RUN and settings.hostinger_enabled:
        remote = MediaUploader(
            FtpTarget.from_settings(settings), settings.MEDIA_BASE_URL, parts.http
        )
    health = DailyHealth(
        HealthDeps(
            store=store,
            usage=SqliteUsageStore(parts.database),
            sender=ops_bot,
            chat_id=chat,
            groq_daily_requests=settings.GROQ_DAILY_REQUESTS,
            token_check=tokens.warn_if_expiring,
        )
    )
    return Upkeep(
        health=health,
        disk=DiskCheck(settings.DB_PATH.parent, parts.alerts),
        cleanup=CardCleanup(store, settings.cards_dir, remote, parts.alerts),
        backup=Backup(store, settings.DB_PATH.parent / BACKUP_FOLDER),
        review=FeedReview(parts.sources, store, ops_bot, chat),
    )
