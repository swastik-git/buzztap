"""Instagram: the token works and belongs to the configured account."""

import httpx
from pydantic import BaseModel

from buzztap.doctor.deps import DoctorDeps
from buzztap.doctor.results import CheckResult, fail, ok, warn

GRAPH_URL = "https://graph.instagram.com"
# Names of rows in the key-value table, not secrets.
TOKEN_KEY = "ig_token"  # noqa: S105
TOKEN_EXPIRY_KEY = "ig_token_expires_at"  # noqa: S105


class _Me(BaseModel):
    user_id: str | int | None = None
    id: str | int | None = None
    username: str = "?"


class _ErrorBody(BaseModel):
    code: int | None = None


class _ErrorReply(BaseModel):
    error: _ErrorBody = _ErrorBody()


async def check_instagram(deps: DoctorDeps) -> list[CheckResult]:
    """A refreshed token stored in the database wins over the one in `.env`."""
    settings = deps.settings
    deps.database.migrate()
    token = deps.database.kv_get(TOKEN_KEY) or settings.IG_ACCESS_TOKEN.get_secret_value()
    if not token or not settings.IG_USER_ID:
        return [fail("instagram", "not set: IG_USER_ID and/or IG_ACCESS_TOKEN")]
    response = await deps.http.get(
        f"{GRAPH_URL}/{settings.IG_API_VERSION}/me",
        params={"fields": "user_id,username", "access_token": token},
    )
    if response.status_code != httpx.codes.OK:
        return [fail("instagram", _describe_error(response))]
    me = _Me.model_validate_json(response.content)
    found = str(me.user_id or me.id or "")
    if found != settings.IG_USER_ID:
        return [fail("instagram", f"token belongs to user id {found}, not IG_USER_ID")]
    return [ok("instagram", f"token valid for @{me.username}"), _expiry(deps)]


def _describe_error(response: httpx.Response) -> str:
    try:
        code = _ErrorReply.model_validate_json(response.content).error.code
    except ValueError:
        code = None
    return f"token check failed: HTTP {response.status_code}, error code {code or '?'}"


def _expiry(deps: DoctorDeps) -> CheckResult:
    expiry = deps.database.kv_get(TOKEN_EXPIRY_KEY)
    if expiry:
        return ok("instagram expiry", expiry)
    return warn("instagram expiry", "unknown until the first refresh (Phase 4)")
