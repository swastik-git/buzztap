"""Ask the model chain for a JSON answer."""

import logging
from collections.abc import Callable, Mapping

from buzztap.llm.errors import (
    InvalidJSONError,
    LLMInputTooLargeError,
    LLMUnavailableError,
    ProviderError,
)
from buzztap.llm.json_reply import parse_json_object
from buzztap.llm.models import ChatRequest, LLMResult, Message, ModelRef, Provider, Task
from buzztap.llm.ports import ChatCompleter
from buzztap.llm.quota import QuotaMonitor
from buzztap.llm.tokens import estimate_tokens
from buzztap.ops.ports import Alerter

log = logging.getLogger(__name__)

MAX_CALL_TOKENS = 6000  # prompt plus completion, inside Groq's 8K tokens per minute
DEFAULT_MAX_OUTPUT_TOKENS = 2000
TEMPERATURE: Mapping[Task, float] = {"eval": 0.2, "draft": 0.7}
REPAIR_PROMPT = (
    "Your last reply was not a valid JSON object. Reply again with only the JSON object."
)
_REPAIR_CONTEXT_CHARS = 2000
_AUTH_FAILURES = (401, 403)

ChainBuilder = Callable[[Task], list[ModelRef]]


class LLMClient:
    """Tries each model in turn; records usage; alerts when none works."""

    def __init__(
        self,
        providers: Mapping[Provider, ChatCompleter],
        chain: ChainBuilder,
        quota: QuotaMonitor,
        alerter: Alerter,
    ) -> None:
        """`chain` lists the models for a task, restricted to `providers`."""
        self._providers = providers
        self.chain = chain
        self._quota = quota
        self._alerter = alerter

    async def complete_json(
        self, task: Task, system: str, user: str, *, max_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    ) -> LLMResult:
        """Return a JSON object from the first model that produces one.

        Args:
            task: Selects the models and temperature.
            system: System prompt.
            user: User prompt.
            max_tokens: Completion budget.

        Returns:
            The parsed object and which model wrote it.

        Raises:
            LLMInputTooLargeError: The call would exceed `MAX_CALL_TOKENS`.
            LLMUnavailableError: Every model failed (an alert is sent).
        """
        _check_size(system, user, max_tokens)
        messages = (Message("system", system), Message("user", user))
        failures = []
        for ref in self.chain(task):
            try:
                return await self.ask_model(ref, task, messages, max_tokens)
            except (InvalidJSONError, ProviderError) as exc:
                await self._report_failure(ref, exc)
                failures.append(f"{ref.model}: {exc}")
        summary = "; ".join(failures) or "no provider has an API key"
        await self._alerter.alert("llm_all_failed", f"all LLM models failed for {task}: {summary}")
        raise LLMUnavailableError(summary)

    async def ask_model(
        self, ref: ModelRef, task: Task, messages: tuple[Message, ...], max_tokens: int
    ) -> LLMResult:
        """Ask one model, with a single repair retry if the reply is not JSON.

        Raises:
            InvalidJSONError: Both replies were unusable.
            ProviderError: The call failed.
        """
        request = ChatRequest(ref.model, messages, TEMPERATURE[task], max_tokens)
        reply = await self._send(ref, request)
        try:
            return LLMResult(parse_json_object(reply), ref.provider, ref.model)
        except InvalidJSONError:
            repair = (
                *messages,
                Message("assistant", reply[:_REPAIR_CONTEXT_CHARS]),
                Message("user", REPAIR_PROMPT),
            )
            request = ChatRequest(ref.model, repair, TEMPERATURE[task], max_tokens)
            reply = await self._send(ref, request)
            return LLMResult(parse_json_object(reply), ref.provider, ref.model)

    async def close(self) -> None:
        """Close every provider."""
        for provider in self._providers.values():
            await provider.close()

    async def _send(self, ref: ModelRef, request: ChatRequest) -> str:
        reply = await self._providers[ref.provider].complete(request)
        await self._quota.record(ref, reply)
        return reply.content

    async def _report_failure(self, ref: ModelRef, exc: Exception) -> None:
        log.warning(
            "model failed",
            extra={"provider": ref.provider, "model": ref.model, "reason": str(exc)},
        )
        if isinstance(exc, ProviderError) and exc.status in _AUTH_FAILURES:
            await self._alerter.alert(
                f"llm_auth_{ref.provider}", f"{ref.provider} rejected the API key ({exc})"
            )


def _check_size(system: str, user: str, max_tokens: int) -> None:
    estimated = estimate_tokens(system) + estimate_tokens(user) + max_tokens
    if estimated > MAX_CALL_TOKENS:
        raise LLMInputTooLargeError(
            f"about {estimated} tokens, the limit is {MAX_CALL_TOKENS}: trim the input"
        )
