"""Groq and OpenRouter: the key works and the configured models exist."""

import httpx
from pydantic import BaseModel

from buzztap.doctor.deps import DoctorDeps, missing_settings
from buzztap.doctor.results import CheckResult, fail, ok, warn
from buzztap.llm.factory import BASE_URLS

# The build plan allows an OpenRouter key limit of $0 or $1.
MAX_OPENROUTER_LIMIT_USD = 1


class _Model(BaseModel):
    id: str


class _ModelList(BaseModel):
    data: list[_Model]


class _KeyData(BaseModel):
    limit: float | None = None


class _KeyInfo(BaseModel):
    data: _KeyData


async def check_groq(deps: DoctorDeps) -> list[CheckResult]:
    """Listing models costs no generation quota."""
    if missing := missing_settings("groq", deps.settings, "GROQ_API_KEY"):
        return [missing]
    settings = deps.settings
    wanted = [settings.GROQ_EVAL_MODEL, settings.GROQ_DRAFT_MODEL, settings.GROQ_FALLBACK_MODEL]
    key = settings.GROQ_API_KEY.get_secret_value()
    return [await _check_models("groq", deps.http, BASE_URLS["groq"], key, wanted)]


async def check_openrouter(deps: DoctorDeps) -> list[CheckResult]:
    """Check the key's credit limit and the free model list."""
    if missing := missing_settings("openrouter", deps.settings, "OPENROUTER_API_KEY"):
        return [missing]
    key = deps.settings.OPENROUTER_API_KEY.get_secret_value()
    base = BASE_URLS["openrouter"]
    response = await deps.http.get(f"{base}/key", headers=_auth(key))
    if response.status_code != httpx.codes.OK:
        return [fail("openrouter", f"key rejected: HTTP {response.status_code}")]
    limit = _KeyInfo.model_validate_json(response.content).data.limit
    models = deps.settings.or_models
    return [
        _judge_limit(limit),
        await _check_models("openrouter models", deps.http, base, key, models),
    ]


def _judge_limit(limit: float | None) -> CheckResult:
    if limit is None:
        return warn("openrouter key", "no credit limit set; set it to $0 (or $1)")
    if limit > MAX_OPENROUTER_LIMIT_USD:
        return warn("openrouter key", f"credit limit is ${limit:g}; the plan wants $0 (or $1)")
    return ok("openrouter key", f"valid; credit limit ${limit:g}")


async def _check_models(
    name: str, http: httpx.AsyncClient, base: str, key: str, wanted: list[str]
) -> CheckResult:
    response = await http.get(f"{base}/models", headers=_auth(key))
    if response.status_code != httpx.codes.OK:
        return fail(name, f"model list failed: HTTP {response.status_code}")
    listed = {m.id for m in _ModelList.model_validate_json(response.content).data}
    unique = list(dict.fromkeys(wanted))
    absent = [m for m in unique if m not in listed]
    if absent:
        return fail(name, f"not available: {', '.join(absent)}")
    return ok(name, f"key valid; models ok: {', '.join(unique)}")


def _auth(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}
