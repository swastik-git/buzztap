"""Chat completions over any OpenAI-compatible API (Groq, OpenRouter)."""

from dataclasses import dataclass
from typing import Any

import httpx
import openai
from openai.types.chat import ChatCompletion

from buzztap.llm.errors import ProviderError
from buzztap.llm.models import ChatReply, ChatRequest
from buzztap.llm.tokens import estimate_tokens

_JSON_MODE = {"type": "json_object"}


@dataclass(frozen=True)
class ProviderConfig:
    """How to talk to one provider."""

    api_key: str
    base_url: str
    timeout: float
    # Sent only to models whose id contains `reasoning_model_marker`.
    reasoning_effort: str | None = None
    reasoning_model_marker: str = "gpt-oss"
    # Some free models reject JSON mode; retry them without it.
    retry_without_json_mode: bool = False


class OpenAIChatClient:
    """Implements the LLM `ChatCompleter` interface."""

    def __init__(
        self, config: ProviderConfig, http_client: httpx.AsyncClient | None = None
    ) -> None:
        """SDK retries are off: the model fallback chain is the retry."""
        self._config = config
        self._client = openai.AsyncOpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
            timeout=config.timeout,
            max_retries=0,
            http_client=http_client,
        )

    async def complete(self, request: ChatRequest) -> ChatReply:
        """Run one completion.

        Raises:
            ProviderError: HTTP error, timeout or connection failure.
        """
        arguments = self._arguments(request)
        try:
            response = await self._create(arguments)
        except openai.APIStatusError as exc:
            raise ProviderError(f"HTTP {exc.status_code}", exc.status_code) from exc
        except openai.APIError as exc:
            raise ProviderError(type(exc).__name__) from exc
        return _to_reply(request, response)

    async def close(self) -> None:
        """Release the connection pool."""
        await self._client.close()

    def _arguments(self, request: ChatRequest) -> dict[str, Any]:
        arguments: dict[str, Any] = {
            "model": request.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "response_format": _JSON_MODE,
        }
        marker = self._config.reasoning_model_marker
        if self._config.reasoning_effort and marker in request.model:
            arguments["extra_body"] = {"reasoning_effort": self._config.reasoning_effort}
        return arguments

    async def _create(self, arguments: dict[str, Any]) -> ChatCompletion:
        completions = self._client.chat.completions
        try:
            response: ChatCompletion = await completions.create(**arguments)
        except openai.BadRequestError as exc:
            if not self._config.retry_without_json_mode or "response_format" not in str(exc):
                raise
            plain = {k: v for k, v in arguments.items() if k != "response_format"}
            response = await completions.create(**plain)
        return response


def _to_reply(request: ChatRequest, response: ChatCompletion) -> ChatReply:
    content = (response.choices[0].message.content or "") if response.choices else ""
    usage = response.usage
    if usage:
        return ChatReply(content, usage.prompt_tokens, usage.completion_tokens)
    sent = sum(estimate_tokens(m.content) for m in request.messages)
    return ChatReply(content, sent, estimate_tokens(content))
