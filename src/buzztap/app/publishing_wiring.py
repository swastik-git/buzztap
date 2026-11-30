"""Wire publishing and the Instagram token."""

from dataclasses import dataclass
from datetime import timedelta

from buzztap.app.parts import Parts
from buzztap.clients.instagram import InstagramClient
from buzztap.clients.n8n import WebhookHook
from buzztap.publishing.container import ContainerFinisher
from buzztap.publishing.service import PublishConfig, Publisher, PublisherDeps
from buzztap.publishing.tokens import TokenKeeper, current_token
from buzztap.storage.drafts import SqliteDraftStore
from buzztap.storage.posts import SqlitePostStore


@dataclass(frozen=True)
class Publishing:
    """The publisher and the token keeper."""

    publisher: Publisher
    tokens: TokenKeeper


def build_publishing(parts: Parts) -> Publishing:
    """Assemble publishing. The newest stored token is used for every call."""
    settings = parts.settings
    hook = WebhookHook(
        parts.http,
        settings.N8N_POST_WEBHOOK.get_secret_value(),
        settings.N8N_WEBHOOK_SECRET.get_secret_value(),
    )

    def token() -> str:
        return current_token(parts.database, settings.IG_ACCESS_TOKEN.get_secret_value())

    instagram = InstagramClient(parts.http, settings.IG_API_VERSION, settings.IG_USER_ID, token)
    configured = settings.instagram_enabled
    cooldown = timedelta(hours=settings.COOLDOWN_H)
    posts = SqlitePostStore(parts.database)
    finisher = ContainerFinisher(posts, instagram, parts.alerts, cooldown, hook=hook)
    publisher = Publisher(
        PublisherDeps(SqliteDraftStore(parts.database), posts, instagram, finisher, parts.alerts),
        PublishConfig(dry_run=settings.DRY_RUN, configured=configured, cooldown=cooldown),
    )
    tokens = TokenKeeper(parts.database, instagram, parts.alerts, configured=configured)
    return Publishing(publisher, tokens)
