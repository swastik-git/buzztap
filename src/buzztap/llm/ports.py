"""Interfaces the LLM logic depends on."""

from typing import Protocol

from buzztap.llm.models import ChatReply, ChatRequest, UsageTotals


class ChatCompleter(Protocol):
    """A provider that can complete a chat."""

    async def complete(self, request: ChatRequest) -> ChatReply:
        """Return the reply or raise `ProviderError`."""
        ...

    async def close(self) -> None:
        """Release resources."""
        ...


class UsageStore(Protocol):
    """Persists daily usage."""

    def record(self, day: str, provider: str, model: str, tokens_in: int, tokens_out: int) -> None:
        """Add one request."""
        ...

    def totals(self, day: str, provider: str, model: str | None = None) -> UsageTotals:
        """Sum usage for a provider or one model."""
        ...
