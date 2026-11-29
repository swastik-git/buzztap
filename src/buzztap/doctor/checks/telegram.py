"""Both bots: the token works and the owner's chat is reachable."""

from buzztap.clients.telegram import TelegramClient, TelegramError
from buzztap.doctor.deps import DoctorDeps, missing_settings
from buzztap.doctor.results import CheckResult, fail, ok

BOTS = (("telegram news bot", "TG_NEWS_BOT_TOKEN"), ("telegram ops bot", "TG_OPS_BOT_TOKEN"))
TEST_MESSAGE = "✅ BuzzTap doctor test message"


async def check_telegram(deps: DoctorDeps) -> list[CheckResult]:
    """Check each bot, that they differ, and optionally send a test message."""
    results = [await _check_bot(deps, name, field) for name, field in BOTS]
    settings = deps.settings
    news = settings.TG_NEWS_BOT_TOKEN.get_secret_value()
    ops_token = settings.TG_OPS_BOT_TOKEN.get_secret_value()
    if news and news == ops_token:
        results.append(fail("telegram bots", "both bots use the same token; create two bots"))
    if deps.options.send_test:
        client = TelegramClient(deps.http, ops_token)
        sent = await client.send_message(settings.TELEGRAM_ALLOWED_CHAT_ID, TEST_MESSAGE)
        name = "telegram test send"
        results.append(ok(name, "ops bot") if sent else fail(name, "send failed"))
    return results


async def _check_bot(deps: DoctorDeps, name: str, field: str) -> CheckResult:
    if missing := missing_settings(name, deps.settings, field, "TELEGRAM_ALLOWED_CHAT_ID"):
        return missing
    client = TelegramClient(deps.http, getattr(deps.settings, field).get_secret_value())
    try:
        username = await client.bot_username()
    except TelegramError as exc:
        return fail(name, str(exc))
    if not await client.can_reach_chat(deps.settings.TELEGRAM_ALLOWED_CHAT_ID):
        return fail(name, f"@{username} cannot see your chat: send it /start and check the chat ID")
    return ok(name, f"@{username}, chat reachable")
