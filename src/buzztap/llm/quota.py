"""Record usage and warn before a free-tier daily limit is reached."""

from dataclasses import dataclass

from buzztap.common.clock import Clock, utc_now
from buzztap.llm.models import ChatReply, ModelRef
from buzztap.llm.ports import UsageStore
from buzztap.ops.ports import Alerter


@dataclass(frozen=True)
class QuotaLimits:
    """Daily free-tier limits and the warning threshold in percent."""

    groq_requests: int
    groq_tokens: int
    openrouter_requests: int
    warn_pct: int


class QuotaMonitor:
    """Groq limits are per model; OpenRouter's are per account."""

    def __init__(
        self, store: UsageStore, alerter: Alerter, limits: QuotaLimits, clock: Clock = utc_now
    ) -> None:
        """Days are UTC dates, matching when provider quotas reset."""
        self._store = store
        self._alerter = alerter
        self._limits = limits
        self._clock = clock

    async def record(self, ref: ModelRef, reply: ChatReply) -> None:
        """Store one request and alert if a limit is nearly used up."""
        day = self._clock().strftime("%Y-%m-%d")
        self._store.record(day, ref.provider, ref.model, reply.tokens_in, reply.tokens_out)
        scope = ref.model if ref.provider == "groq" else ref.provider
        for kind, used, limit in self._usage(day, ref):
            if used * 100 >= limit * self._limits.warn_pct:
                await self._alerter.alert(
                    f"llm_quota_{scope}_{kind}",
                    f"{scope} has used {used} of {limit} daily {kind} ({used * 100 // limit}%)",
                )

    def _usage(self, day: str, ref: ModelRef) -> list[tuple[str, int, int]]:
        """Return (kind, used, limit) rows that apply to this model."""
        if ref.provider == "groq":
            totals = self._store.totals(day, ref.provider, ref.model)
            return [
                ("requests", totals.requests, self._limits.groq_requests),
                ("tokens", totals.tokens, self._limits.groq_tokens),
            ]
        totals = self._store.totals(day, ref.provider)
        return [("requests", totals.requests, self._limits.openrouter_requests)]
