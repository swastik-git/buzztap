"""Wire the LLM client from settings: the only place that knows the providers."""

import logging

import httpx

from buzztap.clients.openai_chat import OpenAIChatClient, ProviderConfig
from buzztap.config import Settings
from buzztap.llm.chain import build_chain
from buzztap.llm.client import LLMClient
from buzztap.llm.models import Provider
from buzztap.llm.ports import ChatCompleter, UsageStore
from buzztap.llm.quota import QuotaLimits, QuotaMonitor
from buzztap.ops.ports import Alerter

log = logging.getLogger(__name__)

BASE_URLS: dict[Provider, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}


def build_llm_client(
    settings: Settings,
    store: UsageStore,
    alerter: Alerter,
    http_client: httpx.AsyncClient | None = None,
) -> LLMClient:
    """Create providers for the keys that exist and assemble the client."""
    providers = build_providers(settings, http_client)
    limits = QuotaLimits(
        groq_requests=settings.GROQ_DAILY_REQUESTS,
        groq_tokens=settings.GROQ_DAILY_TOKENS,
        openrouter_requests=settings.OR_DAILY_REQUESTS,
        warn_pct=settings.LLM_DAILY_WARN_PCT,
    )
    return LLMClient(
        providers,
        lambda task: build_chain(settings, task, providers.keys()),
        QuotaMonitor(store, alerter, limits),
        alerter,
    )


def build_providers(
    settings: Settings, http_client: httpx.AsyncClient | None = None
) -> dict[Provider, ChatCompleter]:
    """A provider without an API key is left out of the chain, with a warning."""
    keys: dict[Provider, str] = {
        "groq": settings.GROQ_API_KEY.get_secret_value(),
        "openrouter": settings.OPENROUTER_API_KEY.get_secret_value(),
    }
    providers: dict[Provider, ChatCompleter] = {}
    for name, key in keys.items():
        if not key:
            log.warning("no API key, provider left out of the chain", extra={"provider": name})
            continue
        config = ProviderConfig(
            api_key=key,
            base_url=BASE_URLS[name],
            timeout=settings.LLM_TIMEOUT_SEC,
            reasoning_effort=settings.GROQ_REASONING_EFFORT if name == "groq" else None,
            retry_without_json_mode=name == "openrouter",
        )
        providers[name] = OpenAIChatClient(config, http_client)
    return providers
