"""LLM failures."""


class LLMError(RuntimeError):
    """Base class for LLM failures."""


class LLMInputTooLargeError(LLMError):
    """The prompt exceeds the per-call token budget; the caller must trim it."""


class LLMUnavailableError(LLMError):
    """Every model in the chain failed."""


class InvalidJSONError(LLMError):
    """A model did not return a JSON object."""


class ProviderError(LLMError):
    """A provider call failed (HTTP status, timeout or connection)."""

    def __init__(self, reason: str, status: int | None = None) -> None:
        """Keep the HTTP status when there is one."""
        super().__init__(reason)
        self.status = status
