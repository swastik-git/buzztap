"""The few Telegram Bot API calls that need no polling."""

import html
import logging
from collections.abc import Mapping
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE_CHARS = 3500
# Telegram counts text after parsing the HTML; links inside href do not count.
MAX_HTML_CHARS = 9000


class TelegramError(RuntimeError):
    """Telegram rejected a call or answered with something unexpected."""


class _Bot(BaseModel):
    username: str


class _GetMe(BaseModel):
    result: _Bot


class TelegramClient:
    """One bot. An empty token makes sends fail quietly and lookups raise."""

    def __init__(self, http: httpx.AsyncClient, token: str) -> None:
        """Use `http` for every call with this bot token."""
        self._http = http
        self._base = f"{TELEGRAM_API}/bot{token}" if token else ""

    async def send_message(self, chat_id: str, text: str, *, silent: bool = False) -> bool:
        """Send plain text.

        Not retried: a timed-out send may have arrived, and a retry would duplicate it.

        Args:
            chat_id: Recipient.
            text: Plain text; it is HTML-escaped and truncated.
            silent: Deliver without a notification sound.

        Returns:
            True if Telegram accepted it. Never raises.
        """
        payload = {
            "chat_id": chat_id,
            "text": html.escape(text[:MAX_MESSAGE_CHARS]),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "disable_notification": silent,
        }
        return await self._post_message(chat_id, payload)

    async def _post_message(self, chat_id: str, payload: Mapping[str, Any]) -> bool:
        if not self._base or not chat_id:
            log.warning("message not sent: Telegram is not configured")
            return False
        try:
            response = await self._http.post(f"{self._base}/sendMessage", json=payload)
        except httpx.HTTPError as exc:
            log.warning("message failed: %s", type(exc).__name__)
            return False
        if response.status_code != httpx.codes.OK:
            log.warning("message rejected", extra={"http_status": response.status_code})
            return False
        return True

    async def send_html(
        self, chat_id: str, text: str, keyboard: Mapping[str, Any] | None = None
    ) -> bool:
        """Send HTML the caller has already escaped, with optional inline buttons.

        Not retried, for the same reason as `send_message`.

        Args:
            chat_id: Recipient.
            text: Telegram HTML, at most `MAX_HTML_CHARS` characters.
            keyboard: `reply_markup` object.

        Returns:
            True if Telegram accepted it. Never raises.
        """
        if len(text) > MAX_HTML_CHARS:
            log.warning("message too long to send", extra={"length": len(text)})
            return False
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if keyboard:
            payload["reply_markup"] = dict(keyboard)
        return await self._post_message(chat_id, payload)

    async def bot_username(self) -> str:
        """Return the bot's @username without the `@`.

        Raises:
            TelegramError: The token is rejected or the reply is malformed.
            httpx.HTTPError: Network failure.
        """
        response = await self._http.get(f"{self._base}/getMe")
        if response.status_code != httpx.codes.OK:
            raise TelegramError(f"token rejected: HTTP {response.status_code}")
        try:
            return _GetMe.model_validate_json(response.content).result.username
        except ValidationError as exc:
            raise TelegramError("unexpected reply to getMe") from exc

    async def can_reach_chat(self, chat_id: str) -> bool:
        """Tell whether the bot can see the chat (the user has sent it `/start`)."""
        response = await self._http.get(f"{self._base}/getChat", params={"chat_id": chat_id})
        return response.status_code == httpx.codes.OK
