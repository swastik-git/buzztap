"""The python-telegram-bot adapter (long polling), restricted to one chat."""

import logging
from collections.abc import Callable, Coroutine
from typing import Any

from telegram import LinkPreviewOptions, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

from buzztap.telegram_bot.callbacks import Callbacks
from buzztap.telegram_bot.commands import Commands

log = logging.getLogger(__name__)

BotApp = Application[Any, Any, Any, Any, Any, Any]
Handler = Callable[[Update, ContextTypes.DEFAULT_TYPE], Coroutine[Any, Any, None]]
ALLOWED_UPDATES = ["message", "callback_query"]


def build_bot(token: str, chat_id: int, commands: Commands, callbacks: Callbacks) -> BotApp:
    """Create the bot. Messages from any other chat are ignored.

    Args:
        token: News bot token.
        chat_id: The only chat that is answered.
        commands: Command replies.
        callbacks: Button handling.

    Returns:
        The application, not yet started.
    """
    app: BotApp = ApplicationBuilder().token(token).build()
    only_owner = filters.Chat(chat_id=chat_id)
    for name in commands.names:
        app.add_handler(CommandHandler(name, _command(name, commands), filters=only_owner))
    app.add_handler(CallbackQueryHandler(_button(chat_id, callbacks)))
    app.add_error_handler(_log_error)
    return app


async def start_bot(app: BotApp) -> None:
    """Connect and start polling.

    Raises:
        telegram.error.TelegramError: The token or the network failed.
    """
    await app.initialize()
    await app.start()
    assert app.updater is not None  # noqa: S101 - polling apps always have one
    await app.updater.start_polling(allowed_updates=ALLOWED_UPDATES)
    log.info("news bot polling")


async def stop_bot(app: BotApp) -> None:
    """Stop polling and release connections; safe after a partial start."""
    if app.updater is not None and app.updater.running:
        await app.updater.stop()
    if app.running:
        await app.stop()
    await app.shutdown()


def _command(name: str, commands: Commands) -> Handler:
    async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message = update.effective_message
        if message is None:
            return
        await message.reply_text(
            commands.handle(name, context.args or []),
            parse_mode=ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )

    return handle


def _button(chat_id: int, callbacks: Callbacks) -> Handler:
    async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        chat = update.effective_chat
        if query is None or chat is None or chat.id != chat_id:
            return
        await query.answer(callbacks.handle(query.data or ""))

    return handle


async def _log_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("bot update failed: %s", type(context.error).__name__, exc_info=context.error)
