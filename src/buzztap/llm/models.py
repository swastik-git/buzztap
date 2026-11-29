"""Data passed between the LLM logic and its adapters."""

from dataclasses import dataclass
from typing import Any, Literal

Task = Literal["eval", "draft"]
Provider = Literal["groq", "openrouter"]
Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ModelRef:
    """One model at one provider."""

    provider: Provider
    model: str


@dataclass(frozen=True)
class Message:
    """One chat message."""

    role: Role
    content: str


@dataclass(frozen=True)
class ChatRequest:
    """Everything needed for one completion."""

    model: str
    messages: tuple[Message, ...]
    temperature: float
    max_tokens: int


@dataclass(frozen=True)
class ChatReply:
    """What a provider returned."""

    content: str
    tokens_in: int
    tokens_out: int


@dataclass(frozen=True)
class LLMResult:
    """A parsed answer and the model that produced it."""

    data: dict[str, Any]
    provider: Provider
    model: str


@dataclass(frozen=True)
class UsageTotals:
    """Requests and tokens used."""

    requests: int
    tokens: int
